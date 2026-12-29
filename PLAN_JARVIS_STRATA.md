# INSTALLATION PLAN: Strata + Qwen4

> **Historical installation plan.** Do not follow this for the current production primary. The live `:8082` is raw `llama.cpp` 1.2.0-dev Q4_K_XL; Strata 0.2.37 is installed but stopped; `:8081` is exited; `:8080` is free. See `README.md` §Corrected live architecture and `docs/jarvis/phase5/03-target-roadmap-acceptance.md` §5.2. This plan is retained for the older Strata install record.
## 1. Environment Audit (Complete)
- OS: Bazzite (Fedora Atomic)
- GPU 0: RTX 3060 Ti 8GB (Voice Target)
- GPU 1: RTX 3060 12GB (LLM Target)
- RAM: 64GB (Available: 47GB)
- Disk: 878GB Free

## 2. Strata Installation
- Command: `curl -fsSL --connect-timeout 15 --max-time 120 https://github.com/Niko1221/Strata/releases/latest/download/install.sh -o install.sh && sh install.sh`
- Version Target: 0.2.37

## 3. Model Deployment
- Model: `strata-engine/Qwen4-35B-A3B-Strata`
- Deployment Strategy:
    - Use GPU 1 (RTX 3060 12GB) for Primary Inference.
    - Select `Compact-v3` tier.
    - Context: 64K.

## 4. Verification Steps
1. Verify Strata version is 0.2.37.
2. Verify Model download success.
3. Start Strata server.
4. Verify API endpoint health: `curl http://127.0.0.1:8080/v1/models`.
5. Verify GPU 1 utilization (VRAM/Compute) via `nvidia-smi`.
6. Verify GPU 0 is not heavily utilized by LLM.
7. Verify context limit is 65536.
