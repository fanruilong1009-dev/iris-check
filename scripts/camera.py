from io import BytesIO
import os
from pathlib import Path
import numpy as np
from PIL import Image
from iris import extract, distance


def candidate(rgb):
    buf = BytesIO()
    Image.fromarray(rgb).save(buf, format="PNG")
    code, info = extract(buf)
    return info["usable_columns"] * min(info["detail"], 18), code


def process(mode, eye, code):
    import win32crypt as dp
    folder = Path(os.environ["LOCALAPPDATA"]) / "IrisCheck"
    folder.mkdir(exist_ok=True)
    path = folder / (eye + ".bin")
    entropy = ("iris-camera-v1-" + eye).encode()
    if mode == "e":
        sealed = dp.CryptProtectData(np.packbits(code).tobytes(), "IrisCheck", entropy, None, None, 1)
        with path.open("xb") as f:
            f.write(sealed)
        return "Saved"
    _, data = dp.CryptUnprotectData(path.read_bytes(), entropy, None, None, 1)
    ref = np.unpackbits(np.frombuffer(data, np.uint8)).astype(bool).reshape(code.shape)
    return "Distance %.4f" % distance(ref, code)


def main():
    import cv2
    eye = input("本人左眼输入 L，右眼输入 R，回车确认 ").strip().lower()
    if eye not in ("l", "r"):
        return
    cap = cv2.VideoCapture(0)
    title = "IrisCheck"
    try:
        cap.set(cv2.CAP_PROP_FRAME_WIDTH,1920)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT,1080)
        mode, status = "", "Ready"
        while True:
            ok, frame = cap.read()
            if not ok:
                print("无法读取摄像头，请检查权限和占用情况")
                break
            h,w = frame.shape[:2]
            size = min(400,h,w)
            x,y = (w-size)//2,(h-size)//2
            roi = frame[y:y+size,x:x+size]
            if mode:
                try:
                    score, code = candidate(roi[:,:,::-1])
                    if best is None or score > best[0]:
                        best = score, code
                except ValueError as exc:
                    reason = str(exc)
                remaining -= 1
                status = "Scanning %d" % remaining
                if remaining == 0:
                    if best is None:
                        status = "Retry"
                        print(reason)
                    else:
                        try:
                            status = process(mode,eye,best[1])
                        except FileExistsError:
                            status = "Already enrolled"
                        except FileNotFoundError:
                            status = "Enroll first"
                        except Exception:
                            status = "Cannot compare or save"
                    print(status)
                    mode, best = "", None
            preview = cv2.resize(cv2.flip(roi,1),(520,520))
            cv2.circle(preview,(260,260),round(80*520/size),(0,220,255),1)
            for line, pos in [(status,32),("E enroll   C compare   Esc quit",500)]:
                cv2.putText(preview,line,(10,pos),cv2.FONT_HERSHEY_SIMPLEX,.78,(0,255,0),2)
            cv2.imshow(title,preview)
            key = cv2.waitKey(15)
            if key == 27 or cv2.getWindowProperty(title,cv2.WND_PROP_VISIBLE)<1:
                break
            if not mode and key in (101,99,69,67):
                mode, remaining, best = chr(key).lower(), 10, None
    finally:
        cap.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
