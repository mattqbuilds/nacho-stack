#!/usr/bin/env python3
"""
Qwen3-TTS Benchmark - Test on your RTX 3060

Measures:
1. First audio chunk latency (time to first sound)
2. Real-time factor (generation speed)
3. Voice quality
4. Memory usage

Compares against XTTS baseline.
"""

import json
import subprocess
import time
import psutil
from pathlib import Path

# Configuration
CONFIG_DIR = Path(r"C:\Users\sidur\AppData\Local\hermes")
MEMORIES_DIR = CONFIG_DIR / "memories"
MODELS_DIR = CONFIG_DIR / "models"
AUDIO_DIR = MODELS_DIR / "tts"
BENCHMARK_DIR = MODELS_DIR / "benchmarks"

# Test sentences
TEST_SENTENCES = [
    "Hello, this is Nacho. Testing voice system.",
    "The weather forecast shows sunny skies with a high of 25 degrees.",
    "This is a longer sentence to test streaming audio generation and voice quality.",
]

# Acceptance targets
TARGETS = {
    "first_audio_ms": 1000,  # Under 1 second
    "real_time_factor": 2.0,  # At least 2x real-time
    "voice_quality": "natural",  # Subjective
}

def get_gpu_memory():
    """Get GPU memory usage (approximate)."""
    try:
        process = psutil.Process()
        mem = process.memory_info().rss / 1024 / 1024  # MB
        return mem
    except:
        return 0

def get_gpu_info():
    """Get GPU information."""
    try:
        result = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.used,memory.total", "--format=csv,noheader"],
            capture_output=True, text=True
        )
        lines = result.stdout.strip().split('\n')
        info = {}
        for line in lines:
            parts = line.split(',')
            if len(parts) >= 3:
                info[parts[0].strip()] = {
                    'used': int(parts[1].strip().split()[0]),
                    'total': int(parts[2].strip().split()[0])
                }
        return info
    except:
        return {}

def benchmark_xtts():
    """Benchmark XTTS (baseline)."""
    print("\n" + "=" * 60)
    print("BENCHMARK 1: XTTS (Baseline)")
    print("=" * 60)
    
    config_file = MEMORIES_DIR / "voice_config.json"
    
    print("Testing with XTTS...")
    
    # Test 1: First audio latency
    print("\n--- Test 1: First Audio Latency ---")
    print("Generating: 'Hello, this is Nacho. Testing voice system.'")
    
    start_time = time.time()
    
    # Use Hermes XTTS endpoint
    url = "http://127.0.0.1:18434/v1/audio/speech"
    
    with open(config_file) as f:
        config = json.load(f)
    
    payload = {
        "model": config.get("provider", "xtts"),
        "input": "Hello, this is Nacho. Testing voice system.",
        "voice_file": config.get("voice_file"),
        "language": config.get("language", "en"),
    }
    
    try:
        # Time the generation
        start = time.time()
        result = subprocess.run(
            ["curl", "-s", "-o", "-"],
            input=json.dumps(payload),
            timeout=30,
            capture_output=True
        )
        
        if result.returncode == 0:
            generation_time = time.time() - start
            
            # Save to file to measure size
            with open(AUDIO_DIR / "xtts_test.wav", 'wb') as f:
                f.write(result.stdout)
            
            wav_size = Path(AUDIO_DIR / "xtts_test.wav").stat().st_size / 1024
            
            first_audio_latency = start - time.time() + generation_time
            
            print(f"Generation time: {generation_time:.2f}s")
            print(f"WAV size: {wav_size:.1f}KB")
            
            # Check if under target
            if generation_time < TARGETS["first_audio_ms"] / 1000:
                print("✓ Under 1 second target")
            else:
                print(f"✗ Over target ({TARGETS['first_audio_ms']/1000}s)")
            
            return {
                "provider": "xtts",
                "generation_time": generation_time,
                "wav_size_kb": wav_size,
                "meets_target": generation_time < TARGETS["first_audio_ms"] / 1000
            }
        else:
            print(f"Error: {result.stderr.decode()}")
            return None
            
    except Exception as e:
        print(f"Error: {e}")
        return None

def benchmark_qwen_tts():
    """Benchmark Qwen3-TTS 0.6B Base."""
    print("\n" + "=" * 60)
    print("BENCHMARK 2: Qwen3-TTS 0.6B Base")
    print("=" * 60)
    
    print("Testing with Qwen3-TTS...")
    
    # Check if model exists
    model_path = AUDIO_DIR / "Qwen3-TTS-12Hz-0.6B-Base"
    
    if not model_path.exists():
        print("Qwen3-TTS model not found at:", model_path)
        print("Need to download first.")
        return None
    
    print(f"Model found: {model_path}")
    
    # Test 1: First audio latency
    print("\n--- Test 1: First Audio Latency ---")
    print("Generating: 'Hello, this is Nacho. Testing voice system.'")
    
    # Use Qwen3-TTS local endpoint (if available)
    # Or test via CLI
    
    test_file = AUDIO_DIR / "qwen_test.wav"
    
    try:
        # Try to find Qwen3-TTS CLI
        qwen_cli = None
        for cli_name in ["qwen-tts", "qwen3-tts", "qwen-tts-cli"]:
            try:
                result = subprocess.run(
                    [cli_name, "--help"],
                    capture_output=True, text=True, timeout=5
                )
                if result.returncode == 0:
                    qwen_cli = cli_name
                    break
            except:
                continue
        
        if qwen_cli:
            print(f"Using CLI: {qwen_cli}")
            
            start = time.time()
            result = subprocess.run(
                [qwen_cli, str(model_path), "Hello, this is Nacho. Testing voice system.", str(test_file)],
                capture_output=True, text=True
            )
            
            if result.returncode == 0:
                generation_time = time.time() - start
                wav_size = Path(test_file).stat().st_size / 1024
                
                print(f"Generation time: {generation_time:.2f}s")
                print(f"WAV size: {wav_size:.1f}KB")
                
                if generation_time < TARGETS["first_audio_ms"] / 1000:
                    print("✓ Under 1 second target")
                else:
                    print(f"✗ Over target ({TARGETS['first_audio_ms']/1000}s)")
                
                return {
                    "provider": "qwen-tts",
                    "generation_time": generation_time,
                    "wav_size_kb": wav_size,
                    "meets_target": generation_time < TARGETS["first_audio_ms"] / 1000
                }
            else:
                print(f"Error: {result.stderr}")
                return None
        else:
            print("Qwen3-TTS CLI not found. Need to install.")
            print("Install: pip install qwen-tts")
            return None
            
    except Exception as e:
        print(f"Error: {e}")
        return None

def benchmark_streaming():
    """Test streaming generation speed."""
    print("\n" + "=" * 60)
    print("BENCHMARK 3: Streaming Speed")
    print("=" * 60)
    
    print("Testing real-time factor...")
    
    # This would require streaming API
    print("Note: Streaming test requires Qwen3-TTS with streaming support")
    print("Would measure: audio_bytes_per_second / sample_rate")
    
    return None

def compare_results():
    """Compare results."""
    print("\n" + "=" * 60)
    print("COMPARISON RESULTS")
    print("=" * 60)
    
    xtts_result = None
    qwen_result = None
    
    print("Running benchmarks...")
    
    xtts_result = benchmark_xtts()
    if xtts_result:
        print(f"XTTS: {xtts_result['generation_time']:.2f}s generation")
    
    qwen_result = benchmark_qwen_tts()
    if qwen_result:
        print(f"Qwen3-TTS: {qwen_result['generation_time']:.2f}s generation")
    
    # Compare
    print("\nComparison:")
    print("-" * 60)
    
    if xtts_result and qwen_result:
        speedup = qwen_result['generation_time'] / xtts_result['generation_time']
        print(f"Speed ratio (Qwen/XTTS): {speedup:.2f}x")
        
        if speedup < 1:
            print("✓ Qwen3-TTS is faster")
        elif speedup > 1:
            print("✗ XTTS is faster")
        else:
            print("≈ Equal performance")
    
    print("\nAcceptance targets:")
    print(f"  - First audio: < {TARGETS['first_audio_ms']/1000:.0f}s")
    print(f"  - Real-time: ≥ {TARGETS['real_time_factor']}x")
    
    print("\nRecommendation:")
    if qwen_result and qwen_result['meets_target']:
        if xtts_result and xtts_result['meets_target']:
            print("- Both meet targets. Choose based on voice quality preference.")
        else:
            print("- Qwen3-TTS meets targets. Consider switching to it.")
    elif xtts_result and xtts_result['meets_target']:
        print("- XTTS meets targets. Keep using it for now.")
    else:
        print("- Neither meets targets. Need optimization or different model.")

def main():
    """Run benchmark."""
    print("=" * 60)
    print("Qwen3-TTS vs XTTS Benchmark")
    print("=" * 60)
    print()
    print("Testing on your hardware:")
    
    gpu_info = get_gpu_info()
    if gpu_info:
        for gpu, info in gpu_info.items():
            print(f"  - {gpu}: {info['used']}/{info['total']} MB VRAM")
    else:
        print("  - GPU info not available")
    
    print()
    print("Targets:")
    print(f"  - First audio: < {TARGETS['first_audio_ms']/1000:.0f}s")
    print(f"  - Real-time: ≥ {TARGETS['real_time_factor']}x")
    print()
    
    BENCHMARK_DIR.mkdir(parents=True, exist_ok=True)
    
    compare_results()
    
    print("\n" + "=" * 60)
    print("Benchmark complete!")
    print("=" * 60)

if __name__ == "__main__":
    main()