import time
import os
import shutil
import pyautogui
from features.feature_5.core import (
    analyze_screen_with_vision,
    capture_screen_frame,
    extract_text_with_coords,
    find_coordinates_of_text,
    find_next_button_coords,
    get_ai_answer,
    map_norm_point_to_screen,
    map_ocr_point_to_screen,
    normalize_question_signature,
    pytesseract,
)

pyautogui.FAILSAFE = True

def run():
    print("\n" + "█"*70)
    print(" 🤖 ALOA EXAM PILOT (VISION + AUTO-NEXT)")
    print("█"*70)
    print(" [INFO] Full Auto: Gemini Vision + OCR -> Ticks Answer -> Auto-Clicks Next.")
    print(" [STOP] Press Ctrl+C in terminal OR flick mouse to top-left corner anytime.")

    input("\n[ALOA] Press ENTER to Start 10s Timer...")

    print("\n⏳ Starting in 10 Seconds. Switch to Quiz!")
    for i in range(10, 0, -1):
        print(f" {i}...", end=" ", flush=True)
        time.sleep(1)
    print("\n🚀 LAUNCHING!")

    no_mcq_streak = 0
    last_question_sig = ""
    unchanged_streak = 0

    while True:
        try:
            print("\n" + "-"*40)
            print(" 👁️  Scanning...", end="", flush=True)
            frame = capture_screen_frame()
            gray_img = frame["gray"]
            if gray_img is None or int(gray_img.max()) == 0:
                print(" ⚠️ Blank capture (no GUI access). Stopping.")
                break

            ai_result = analyze_screen_with_vision(frame.get("png_bytes") or frame["bgr"])
            ocr_data = None
            if "error" in ai_result:
                full_text, ocr_data = extract_text_with_coords(gray_img)
                if not full_text or len(full_text) < 5:
                    print(" ⚠️ Empty Screen. Retrying in 2s...")
                    time.sleep(2)
                    continue
                ai_result = get_ai_answer(full_text)
            print(" Done.")

            if "error" in ai_result:
                print(f" ❌ {ai_result['error']}")
                time.sleep(2)
                continue

            if not ai_result.get("has_mcq", True):
                stype = ai_result.get("screen_type", "")
                if stype in ("quiz_finished", "submit_confirmation"):
                    print(f" 🏁 Quiz finished ({stype}). Stopping Exam Pilot.")
                    break
                no_mcq_streak += 1
                print(" ℹ️ No MCQ detected on screen.")
                if no_mcq_streak >= 2:
                    print(" 🏁 Quiz appears finished. Stopping Exam Pilot.")
                    break
                time.sleep(1.5)
                continue
            no_mcq_streak = 0

            q_sig = normalize_question_signature(ai_result.get("question_summary") or ai_result.get("correct_option_text"))
            if q_sig and q_sig == last_question_sig:
                unchanged_streak += 1
                if unchanged_streak >= 2:
                    print(" 🏁 Question unchanged — quiz finished or awaiting manual Submit.")
                    break
                time.sleep(1.5)
                continue
            unchanged_streak = 0

            answer_text = ai_result.get("correct_option_text", "")
            option_letter = ai_result.get("option_letter", "")
            progress = ai_result.get("question_progress") or ""
            is_last = bool(ai_result.get("is_last_question", False))
            print(f" 💡 Answer ({progress or 'MCQ'}): {option_letter}) {answer_text}")

            coords = map_norm_point_to_screen(ai_result.get("answer_point"), frame)
            if not coords and (answer_text or option_letter):
                if ocr_data is None:
                    _, ocr_data = extract_text_with_coords(gray_img)
                raw_coords = find_coordinates_of_text(answer_text, ocr_data, option_letter=option_letter)
                coords = map_ocr_point_to_screen(raw_coords, frame)

            if coords:
                print(f" 🎯 Clicking Answer at {coords}")
                pyautogui.moveTo(coords[0], coords[1], duration=0.25)
                pyautogui.click()
            else:
                print(" ⚠️ Answer Coordinates not found.")

            time.sleep(0.45)
            next_coords = map_norm_point_to_screen(ai_result.get("next_point"), frame)
            if not next_coords and not is_last:
                if ocr_data is None:
                    _, ocr_data = extract_text_with_coords(gray_img)
                raw_nc = find_next_button_coords(ocr_data)
                next_coords = map_ocr_point_to_screen(raw_nc, frame)

            if next_coords:
                print(f" ➡️ Clicking Next at {next_coords}")
                pyautogui.moveTo(next_coords[0], next_coords[1], duration=0.25)
                pyautogui.click()
            elif is_last:
                print(" 🏁 Final question answered. Ready for your Submit — stopping.")
                break
            else:
                print(" ⚠️ Next button not detected; waiting for page update...")

            last_question_sig = q_sig
            time.sleep(2.2)

        except pyautogui.FailSafeException:
            print("\n🛑 STOPPED BY USER.")
            break
        except KeyboardInterrupt:
            print("\n🛑 STOPPED BY USER.")
            break
        except Exception as e:
            print(f"Error: {e}")
            time.sleep(2)