from scrc import ScrcpyStream
import ocr
import time
import threading
import cv2 as cv
import os


stop = threading.Event()
latest_ocr = {}


def grab_text(stream: ScrcpyStream):
    global stop, latest_ocr
    st = time.perf_counter()
    last_frame_id = -1
    while not stop.is_set():
        frame_id, img = stream.read_with_id()
        if (last_frame_id == frame_id):
            time.sleep(0.001)
            continue
        if (img is not None):
            last_frame_id = frame_id
            texts = ocr.get_text(img)
            latency = (time.perf_counter()-st)
            st = time.perf_counter()
            latest_ocr = {"texts": texts, "frame_id": frame_id, "latency": latency}
        else:
            print("No image")
            time.sleep(1)


if __name__ == "__main__":

    files = os.listdir("./Screen/")
    i = 1
    for file in files:
        if (str(file).endswith(".jpg")):
            i = max(int(str(file).split(".")[0]), i)
    print(i, "images found..")

    stream = ScrcpyStream(max_size=960, bitrate=16_000_000, max_fps=30)

    try:
        stream.start()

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

        # MAIN LOOP

        last_frame_id = -1
        fps = 0

        threading.Thread(target=grab_text, args=(stream,), daemon=True).start()
        
        st = time.perf_counter()
        last_save_time = time.perf_counter()
        last_frame_count = 0
        last_shown_ocr_id = -1
        while True:
            frame_id, img = stream.read_with_id()

            if img is None:
                time.sleep(0.001)
                continue

            if frame_id == last_frame_id:
                time.sleep(0.001)
                if cv.waitKey(1) & 0xFF == ord("q"):
                    stop.set()
                    break
                continue

            last_frame_id = frame_id
            cv.imshow("Android Stream", img)
            
            result = latest_ocr
            texts = latency_ocr = ocr_frame_id = None

            if result:
                texts = result["texts"]
                latency_ocr = result["latency"]
                ocr_frame_id = result["frame_id"]

            if texts is not None:
                print("\r", end="")
                if (ocr_frame_id != last_shown_ocr_id):
                    for vals in texts[:2]:
                        print(vals["text"], end=", ")
                    print("....", end=" ")
                    for vals in texts[-1:]:
                        print(vals["text"], end=", ")
                    print("\t"*2, end="")
                    last_shown_ocr_id = ocr_frame_id
                    print(f"FPS: {fps:.1f}", end=" | ")
                    print(f"OCR fps: {1/latency_ocr:.1f}", end="\t"*4)
                else:
                    time.sleep(0.005)
            if cv.waitKey(1) & 0xFF == ord("q"):
                stop.set()
                break

            elapsed = time.perf_counter() - last_save_time

            if elapsed >= 3.0:
                # cv.imwrite("./Screen/" + str(i) + ".jpg", img)
                # i += 1
                fps = (stream.total_frames - last_frame_count)/elapsed
                last_frame_count = stream.total_frames
                last_save_time = time.perf_counter()

    except KeyboardInterrupt:
        print("\nCtrl+C received.")
        stop.set()

    finally:
        stop.set()
        stream.close()
        cv.destroyAllWindows()
