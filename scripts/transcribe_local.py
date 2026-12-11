import sys
from pathlib import Path
from faster_whisper import WhisperModel

def main():
    if len(sys.argv) != 5:
        raise SystemExit("Usage: transcribe_local.py INPUT_PATH OUTPUT_DIR LANGUAGE MODEL")

    input_path = Path(sys.argv[1])
    output_dir = Path(sys.argv[2])
    language = sys.argv[3]
    model_name = sys.argv[4]

    if not input_path.is_file():
        raise FileNotFoundError(f"Audio file not found: {input_path}")

    output_dir.mkdir(parents=True, exist_ok=True)
    print(f"Loading {model_name} on CPU (int8)...", flush=True)
    model = WhisperModel(model_name, device="cpu", compute_type="int8")

    segments, info = model.transcribe(
        str(input_path),
        language=language,
        vad_filter=True
    )

    transcript = " ".join(segment.text.strip() for segment in segments).strip()
    transcript_path = output_dir / "transcript.txt"
    transcript_path.write_text(transcript, encoding="utf-8")
    print(f"Detected language: {info.language}")
    print(f"Transcript saved: {transcript_path}")

if __name__ == "__main__":
    main()
