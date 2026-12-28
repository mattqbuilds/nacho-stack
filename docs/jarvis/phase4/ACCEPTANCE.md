# Jarvis/Hermes Acceptance — 2026-12-28

Overall: **PASS**

# Jarvis/Hermes Acceptance Report

Generated: 2026-12-28T23:24:06Z  
Overall: **PASS**

| Check | Status | Required | Detail | Evidence |
|---|---|---|---|---|
| profiles | PASS | yes | required profiles present; extra=['delegtest'] | hermes profile list |
| skills | PASS | yes | four required skill packs present | /var/home/nacho/.hermes/skills/knowledge-management/SKILL.md; /var/home/nacho/.hermes/skills/computer-operator/SKILL.md |
| delegation_mode | PASS | no | current delegation mode is Default (fail-closed); profile_routes is proposed/not applied | hermes delegation config --show |
| agent_zero | PASS | yes | container=present; http=200 | podman ps; curl http://127.0.0.1:5080/ |
| computer_use | PASS | no | historical controlled Kate test evidence present; computer use/code exec were revoked after the test | /var/home/nacho/nacho-stack/docs/jarvis/phase2/evidence/C-computer-use.txt |
| memory | PASS | yes | rc=0; retrieved=True | alpha-7f3 |
| multistep | PASS | no | historical Agent Zero file+browser evidence; host notes artifact verified | /var/home/nacho/nacho-stack/docs/jarvis/phase2/evidence/E-multistep.txt; /var/srv/archive/ai/a0/usr/workdir/phase2-multistep/notes.txt |
| security | PASS | yes | no_8080=True; expected_listeners=True; firewalld=running | ss -ltn; firewall-cmd --state |
| context_ladder | PASS | yes | all required ladder rungs have clean server PASS records | 98304; 131072 |

## Notes

- Context ladder rows are based on `summary.json` with `status=PASS`, a server task ID, and `truncated=0`.
- Historical Phase 2 evidence is revalidated, not re-run, where the host artifact is still present.
- Delegation profile routes remain a proposed gate; default mode is active and fail-closed.
- No inference was sent while the slot was busy; blocked runs are not counted as results.

