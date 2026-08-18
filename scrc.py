import os
import socket
import subprocess
import threading
import time

import av
import cv2 as cv


# ============================================================
# CONFIG
# ============================================================

SCRCPY_DIR = r"C:\Users\Test\Downloads\scrcpy-win64-v3.3.4\scrcpy-win64-v3.3.4"
ADB = os.path.join(SCRCPY_DIR, "adb.exe")
SERVER = os.path.join(SCRCPY_DIR, "scrcpy-server")

SCRCPY_VERSION = "3.3.4"
REMOTE_SERVER = "/data/local/tmp/scrcpy-server-manual.jar"
PORT = 1234
img = None

class ScrcpyStream:
    def __init__(self, max_size=1600, bitrate=16_000_000, max_fps=120):
        self.max_size = max_size
        self.bitrate = bitrate
        self.max_fps = max_fps

        self.sock = None
        self.server_process = None
        self.decoder = None

        self.running = False
        self.decode_thread = None
        self.log_thread = None

        self.latest_frame = None
        self.latest_frame_id = 0

        self.lock = threading.Lock()

        self.total_bytes = 0
        self.total_packets = 0
        self.total_frames = 0

    # ========================================================
    # START
    # ========================================================

    def start(self):
        self._check_files()
        self._check_device()
        self._push_server()
        self._setup_adb_forward()
        self._start_server()

        time.sleep(0.15)

        first_data = self._connect_to_real_video_stream()

        print("\nCreating H.264 decoder...")
        self.decoder = av.CodecContext.create("h264", "r")

        self.running = True
        self._decode_data(first_data)

        self.decode_thread = threading.Thread(target=self._decode_loop, daemon=True)
        self.decode_thread.start()

        print("Decoder thread started.")

    # ========================================================
    # INITIAL SETUP
    # ========================================================

    def _check_files(self):
        if not os.path.isfile(ADB):
            raise FileNotFoundError(f"adb.exe not found:\n{ADB}")

        if not os.path.isfile(SERVER):
            raise FileNotFoundError(f"scrcpy-server not found:\n{SERVER}")

    def _check_device(self):
        print("Checking ADB device...")

        result = subprocess.run([ADB, "get-state"], capture_output=True, text=True)
        state = result.stdout.strip()

        print("ADB:", state)

        if result.returncode != 0 or state != "device":
            raise RuntimeError(f"Android device is not available through ADB.\n\nstdout: {result.stdout}\nstderr: {result.stderr}")

    def _push_server(self):
        print("\nPushing scrcpy server...")
        subprocess.run([ADB, "push", SERVER, REMOTE_SERVER], check=True)

    def _setup_adb_forward(self):
        print("\nRemoving old ADB forwarding...")

        subprocess.run(
            [ADB, "forward", "--remove", f"tcp:{PORT}"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        print("Creating ADB forwarding...")
        subprocess.run([ADB, "forward", f"tcp:{PORT}", "localabstract:scrcpy"], check=True)

        print(f"localhost:{PORT} -> localabstract:scrcpy")

    # ========================================================
    # START AND MONITOR SCRCPY SERVER
    # ========================================================

    def _start_server(self):
        server_command = (
            f"CLASSPATH={REMOTE_SERVER} app_process / com.genymobile.scrcpy.Server "
            f"{SCRCPY_VERSION} log_level=debug tunnel_forward=true audio=false control=false "
            f"cleanup=false raw_stream=true video_codec=h264 video_bit_rate={self.bitrate} "
            f"max_fps={self.max_fps} max_size={self.max_size}"
        )

        print("\nStarting scrcpy-server...\n")
        print(server_command)
        print()

        self.server_process = subprocess.Popen(
            [ADB, "shell", server_command],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )

        self.log_thread = threading.Thread(target=self._server_log_loop, daemon=True)
        self.log_thread.start()

    def _server_log_loop(self):
        if self.server_process is None or self.server_process.stdout is None:
            return

        try:
            for line in self.server_process.stdout:
                line = line.rstrip()

                if line:
                    print("[scrcpy-server]", line)

        except Exception as e:
            if self.running:
                print("[scrcpy-server log error]", repr(e))

    # ========================================================
    # CONNECT
    # ========================================================

    def _connect_to_real_video_stream(self, timeout=10.0):
        """
        adb forward may accept a connection before scrcpy-server
        is actually ready. Retry until real H.264 bytes arrive.
        """

        print("\nWaiting for actual H.264 video stream...")
        print("If the phone screen is completely static, touch/scroll it once.")

        deadline = time.monotonic() + timeout
        attempt = 0

        while time.monotonic() < deadline:
            attempt += 1

            if self.server_process is not None and self.server_process.poll() is not None:
                raise RuntimeError("\nscrcpy-server exited before video became available.\n\nLook at the [scrcpy-server] lines above for the actual Android-side error.")

            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            sock.settimeout(0.75)

            try:
                sock.connect(("127.0.0.1", PORT))

            except OSError:
                sock.close()
                time.sleep(0.05)
                continue

            try:
                data = sock.recv(65536)

            except socket.timeout:
                sock.close()
                print(f"\rConnection attempt {attempt}: connected but no video yet...", end="")
                time.sleep(0.05)
                continue

            except OSError:
                sock.close()
                time.sleep(0.05)
                continue

            if not data:
                sock.close()
                print(f"\rConnection attempt {attempt}: ADB accepted connection, but stream was not ready...", end="")
                time.sleep(0.05)
                continue

            print("\n")
            print("SUCCESS: actual video data received.")
            print("Initial bytes:", len(data))
            print("First 16 bytes:", data[:16].hex(" "))

            self.sock = sock
            self.sock.settimeout(None)

            self.total_bytes += len(data)

            return data

        raise RuntimeError("\n\nTimed out waiting for scrcpy H.264 video.\n\nCheck the [scrcpy-server] logs above.\nAlso try moving something on the phone screen.")

    # ========================================================
    # H264 DECODING
    # ========================================================

    def _decode_data(self, data):
        if not data:
            return

        try:
            packets = self.decoder.parse(data)
            self.total_packets += len(packets)

            for packet in packets:
                frames = self.decoder.decode(packet)

                for frame in frames:
                    image = frame.to_ndarray(format="bgr24")

                    with self.lock:
                        self.latest_frame = image
                        self.latest_frame_id += 1
                        self.total_frames += 1

        except Exception as e:
            print("\nH264 decode error:", repr(e))

    def _decode_loop(self):
        print("\nReceiving and decoding video...")

        try:
            while self.running:
                data = self.sock.recv(65536)

                if not data:
                    print("\nVideo socket closed.")
                    break

                self.total_bytes += len(data)
                self._decode_data(data)

        except OSError as e:
            if self.running:
                print("\nSocket error:", repr(e))

        except Exception as e:
            if self.running:
                print("\nDecoder error:", repr(e))

        finally:
            self.running = False

    # ========================================================
    # GET FRAME
    # ========================================================

    def read(self, copy=False):
        with self.lock:
            frame = self.latest_frame

        if frame is None:
            return None

        return frame.copy() if copy else frame

    def read_with_id(self, copy=False):
        with self.lock:
            frame_id = self.latest_frame_id
            frame = self.latest_frame

        if frame is None:
            return frame_id, None

        return frame_id, frame.copy() if copy else frame

    def close(self):
        print("\nClosing stream...")

        self.running = False

        if self.sock is not None:
            try:
                self.sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

            try:
                self.sock.close()
            except OSError:
                pass

            self.sock = None

        if self.server_process is not None:
            try:
                self.server_process.terminate()
            except Exception:
                pass

            self.server_process = None

        subprocess.run(
            [ADB, "forward", "--remove", f"tcp:{PORT}"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        print("Closed.")




def streaming():
    global img
    stream = ScrcpyStream(max_size=1600, bitrate=16_000_000, max_fps=120)

    try:
        st = time.time()
        stream.start()

        # ----------------------------------------------------
        # WAIT FOR FIRST DECODED FRAME
        # ----------------------------------------------------

        print("\nWaiting for first decoded frame...")

        first_frame_deadline = time.monotonic() + 10

        while True:
            img = stream.read()

            if img is not None:
                break

            if not stream.running:
                raise RuntimeError("Video stream stopped before a frame could be decoded.")

            if time.monotonic() > first_frame_deadline:
                raise RuntimeError("H.264 bytes are arriving, but PyAV did not decode a frame within 10 seconds.")

            time.sleep(0.001)

        print(f"\nFirst Frame Decoded!\nFrame shape: {img.shape}\ndtype: {img.dtype}\n")

        # ----------------------------------------------------
        # MAIN LOOP
        # ----------------------------------------------------

        last_stats_time = time.perf_counter()
        last_frame_count = stream.total_frames
        last_frame_id = -1

        while True:
            frame_id, img = stream.read_with_id()

            if img is None:
                time.sleep(0.001)
                continue

            if frame_id == last_frame_id:
                if cv.waitKey(1) & 0xFF == ord("q"):
                    break

            last_frame_id = frame_id
            img = cv.resize(img, None, fx=0.6, fy=0.6)
            cv.imshow("Direct Android Stream", img)

            if cv.waitKey(1) & 0xFF == ord("q"):
                break

            now = time.perf_counter()
            elapsed = now - last_stats_time

            if elapsed >= 1.0:
                frames_since = stream.total_frames - last_frame_count
                fps = frames_since / elapsed

                print(f"\rFrames: {stream.total_frames} | FPS: {fps:.1f} | Shape: {img.shape}", end="")

                last_frame_count = stream.total_frames
                last_stats_time = now

    except KeyboardInterrupt:
        print("\nCtrl+C received.")

    finally:
        stream.close()
        cv.destroyAllWindows()


if __name__ == "__main__":
    stream = ScrcpyStream(max_size=1600, bitrate=16_000_000, max_fps=120)
    
    try:
        st = time.time()
        stream.start()

        # ----------------------------------------------------
        # WAIT FOR FIRST DECODED FRAME
        # ----------------------------------------------------

        print("\nWaiting for first decoded frame...")

        first_frame_deadline = time.monotonic() + 10

        while True:
            img = stream.read()

            if img is not None:
                break

            if not stream.running:
                raise RuntimeError("Video stream stopped before a frame could be decoded.")

            if time.monotonic() > first_frame_deadline:
                raise RuntimeError("H.264 bytes are arriving, but PyAV did not decode a frame within 10 seconds.")

            time.sleep(0.001)

        print(f"\nFirst Frame Decoded!\nFrame shape: {img.shape}\ndtype: {img.dtype}\n")

        # ----------------------------------------------------
        # MAIN LOOP
        # ----------------------------------------------------

        last_stats_time = time.perf_counter()
        last_frame_count = stream.total_frames
        last_frame_id = -1

        while True:
            frame_id, img = stream.read_with_id()

            if img is None:
                time.sleep(0.001)
                continue

            if frame_id == last_frame_id:
                if cv.waitKey(1) & 0xFF == ord("q"):
                    break

            last_frame_id = frame_id
            img = cv.resize(img, None, fx=0.6, fy=0.6)
            cv.imshow("Direct Android Stream", img)

            if cv.waitKey(1) & 0xFF == ord("q"):
                break

            now = time.perf_counter()
            elapsed = now - last_stats_time

            if elapsed >= 1.0:
                frames_since = stream.total_frames - last_frame_count
                fps = frames_since / elapsed

                print(f"\rFrames: {stream.total_frames} | FPS: {fps:.1f} | Shape: {img.shape}", end="")

                last_frame_count = stream.total_frames
                last_stats_time = now

    except KeyboardInterrupt:
        print("\nCtrl+C received.")

    finally:
        stream.close()
        cv.destroyAllWindows()