from scrc import *
import ocr
import time
import threading
import cv2 as cv
import os
img = None
run = True
texts = None
last_frame_id = frame_id = 1
st = 1
ocr_fps = 0

def grab_text():
    global run, last_frame_id, screen, frame_id, texts, ocr_fps, st
    st = time.perf_counter()
    if (last_frame_id - frame_id > 2):
        st = time.perf_counter()
        return
    if (screen is not None):
        texts = ocr.get_text(screen)
        ocr_fps = 1/(time.perf_counter()-st)
        st = time.perf_counter()
    else:
        print("No image")
        time.sleep(5)


if __name__ == "__main__":
    files = os.listdir("./Screen/")
    i = 1
    for file in files:
        if (str(file).endswith(".jpg")):
            i = max(int(str(file).split(".")[0]), i)
    print(i)
    stream = ScrcpyStream(max_size=960, bitrate=16_000_000, max_fps=60)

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
        # threading.Thread(target=grab_text, daemon=True).start()
        # ----------------------------------------------------
        # MAIN LOOP
        # ----------------------------------------------------

        last_stats_time = time.perf_counter()
        last_frame_count = stream.total_frames
        last_frame_id = -1
        fps = 0
        while True:
            frame_id, img = stream.read_with_id()

            if img is None:
                time.sleep(0.001)
                continue

            if frame_id == last_frame_id:
                if cv.waitKey(1) & 0xFF == ord("q"):
                    run = False
                    break

            last_frame_id = frame_id
            cv.imshow("Direct Android Stream", img)
            # screen = img
            # grab_text()
            if texts is not None:
                for vals in texts:
                    print(vals["text"])
                print(f"FPS: {fps}")
                print(f"OCR fps: {ocr_fps}")
                print("-"*20)
            if cv.waitKey(1) & 0xFF == ord("q"):
                run = False
                break

            now = time.perf_counter()
            elapsed = now - last_stats_time

            if elapsed >= 3.0:
                frames_since = stream.total_frames - last_frame_count
                fps = frames_since / elapsed

                print(f"Frames: {stream.total_frames} | FPS: {fps:.1f} | Shape: {img.shape}")
                cv.imwrite("./Screen/" + str(i) + ".jpg", img)
                i += 1
                last_frame_count = stream.total_frames
                last_stats_time = now

    except KeyboardInterrupt:
        print("\nCtrl+C received.")
        run = False

    finally:
        stream.close()
        cv.destroyAllWindows()
        run = False