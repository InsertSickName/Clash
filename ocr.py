import os
import sys

# ============================================================
# DLL SETUP
# ============================================================

_dll_handles = []

if sys.platform == "win32":
    venv_path = sys.prefix
    dll_dirs = [
        os.path.join(venv_path, r"Lib\site-packages\nvidia\cu13\bin\x86_64"),
        os.path.join(venv_path, r"Lib\site-packages\nvidia\cudnn\bin"),
    ]

    os.environ["PATH"] = os.pathsep.join(dll_dirs) + os.pathsep + os.environ.get("PATH", "")

    for dll_dir in dll_dirs:
        if os.path.isdir(dll_dir):
            _dll_handles.append(os.add_dll_directory(dll_dir))


# ============================================================
# IMPORTS
# ============================================================

from paddleocr import PaddleOCR


# ============================================================
# INITIALIZE OCR ONCE
# ============================================================

ocr = PaddleOCR(
    device="gpu:0",
    lang="en",
    use_doc_orientation_classify=False,
    use_doc_unwarping=False,
    use_textline_orientation=False,
)


# ============================================================
# OCR FUNCTION
# ============================================================

def get_text(image):
    """
    Run OCR on an OpenCV image.

    Returns
    -------
    list[dict]
        Example:
        [{"text": "Hello", "confidence": 0.98, "box": [100, 50, 180, 80]}]
    """

    if image is None:
        raise ValueError("Image cannot be None")
    import time
    # st = time.perf_counter_ns()
    results = ocr.predict(image)
    detections = []
    # print((time.perf_counter_ns()-st)/1e9, "s")

    for result in results:
        result_json = result.json
        data = result_json.get("res", result_json)

        texts = data.get("rec_texts", [])
        scores = data.get("rec_scores", [])
        boxes = data.get("rec_boxes", [])

        for text, score, box in zip(texts, scores, boxes):
            detections.append({
                "text": text,
                "confidence": float(score),
                "box": [int(x) for x in box],
            })

    return detections


# if __name__ == "__main__":
#     import time
#     st = time.time()
#     c = 0
#     for i in range(1, 101):
#         try:
#             image = cv2.imread(r"C:\Users\Test\Coding\Python\Clash Royale\p1\\" + str(i) + ".png")
#             texts = get_text(image)
#             c += 1
#         except:
#             pass
#     print("Average:", (time.time()-st)/c, " | Successfully: ", c)