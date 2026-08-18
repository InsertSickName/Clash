# Source - https://stackoverflow.com/a/7142360
# Posted by icktoofay, modified by community. See post 'Timeline' for change history
# Retrieved 2026-08-09, License - CC BY-SA 4.0


from win32gui import FindWindow, GetWindowRect
import mss
import cv2 as cv
import numpy as np
import subprocess
import time
import os
import easyocr
path = r"C:\Users\Test\Coding\Python\Clash Royale"
reader = easyocr.Reader(['en']) # specify the language  

dir_list = os.listdir(path + r"\p1")

yoff = 40
xoff = 10
ytrim = 20
xtrim = 20

def get_window_pos():
    window_rect = None
    try:
        window_handle = FindWindow(None, "SM-M127G")
        window_rect   = GetWindowRect(window_handle)
        return window_rect
    except Exception as e:
        if e.args[0] == 1400:
            print("Starting app...")
            subprocess.Popen(r"C:\Users\Test\Downloads\scrcpy-win64-v3.3.4\scrcpy-win64-v3.3.4\scrcpy.exe")
            time.sleep(2)
            return None

if (os.path.exists("/p1")):
    files = os.listdir("/p1")
    if (len(files) == 0):
        i = 1
    else: 
        try:
            files = [int(f.split(".")[0]) for f in files]
        except Exception as e:
            i = 1
        i = max(files)
else:
    i = 1


st = time.time()
gtime = time.time()
l = time.time()
state = {"elixir": 0, "p1": 0, "p2": 0, "ep1": 0, "ep2": 0, "gametime": 0, "latency": 1}
while True:
    with mss.MSS() as sct:
        window = get_window_pos()
        if (window is None):
            time.sleep(0.2)
            continue
        x1, y1, x2, y2 = window
        y1 += yoff
        x1 += xoff
        y2 -= ytrim
        x2 -= xtrim
        if window is None:
            continue
        monitor = {"top": y1, "left": x1, "width": x2-x1, "height": y2-y1}
        img = np.array(sct.grab(monitor))
        if (img.shape != (1500, 668, 4)):
            print("Invalid Screen Size!")
            print(img.shape)
            time.sleep(1)
            continue
        deck = img[1305:1450, 153:650]
        elixir = img[1455:1490, 190:225]
        ep1 = img[256:280, 111:167]
        ep2 = img[256:280, 510:565]
        p1 = img[915:935, 113:165]
        p2 = img[915:935, 513:565]
        gametime = img[75:110, 575:660]
        cv.imshow("deck", deck)
        cv.imshow("elixir", elixir)
        cv.imshow("gametime", gametime)
        cv.imshow("p1", p1)
        cv.imshow("p2", p2)
        cv.imshow("ep1", ep1)
        cv.imshow("ep2", ep2)
        cv.waitKey(1)
        try:
            result = reader.readtext(elixir, allowlist='0123456789')
            if result:
                (bbox, text, prob) = result[0]
                if (prob) > 0.9 and text:
                    state["elixir"] = int(text)
        except:
            pass
        try:
            result = reader.readtext(p1, allowlist='0123456789')
            if result: 
                (bbox, text, prob) = result[0]
                if (prob) > 0.9 and text:
                    state["p1"] = int(text)
        except:
            pass
        try:
            result = reader.readtext(p2, allowlist='0123456789')
            if result:
                (bbox, text, prob) = result[0]
                if (prob) > 0.9 and text:
                    state["p2"] = int(text)
        except:
            pass
        try:
            result = reader.readtext(ep1, allowlist='0123456789')
            if result: 
                (bbox, text, prob) = result[0]
                if (prob) > 0.9 and text:
                    state["ep1"] = int(text)
        except:
            pass
        try:
            result = reader.readtext(ep2, allowlist='0123456789')
            if result:
                (bbox, text, prob) = result[0]
                if (prob) > 0.9 and text:
                    state["ep2"] = int(text)
        except:
            pass
        try:
            result = reader.readtext(gametime, allowlist='0123456789:')
            if result: 
                (bbox, text, prob) = result[0]
                if (prob) > 0.9 and ":" in text:
                    gtime = time.time()
                    t = text.split(":")
                    state["gametime"] = int(t[0])*60 + int(t[1])
        except:
            pass
        print(state)

        if (time.time() - gtime > 1 and state["gametime"] > 0):
            state["gametime"] -= 1
            gtime = time.time()
        if (time.time() - st > 3):
            print("saved")
            cv.imwrite("p1/" + str(i) + ".png", p1)
            cv.imwrite("p2/" + str(i) + ".png", p2)
            cv.imwrite("elixir/" + str(i) + ".png", elixir)
            cv.imwrite("time/" + str(i) + ".png", gametime)
            cv.imwrite("Gameplay/" + str(i) + ".png", img)
            i += 1
            st = time.time()
        state["latency"] = round(1/(time.time()-l), 2) 
        l = time.time()

