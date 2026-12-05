| 2026-12-05 | gate selfcorr --alpha-id XgVgPpw0 --live --campaign campaigns/glb_ppa_2026W49 --channel PPA | exit 1 | ValueError: Empty or pending production correlation payload (NEEDS_EVIDENCE) |
| 2026-12-05 | gate selfcorr --alpha-id XgVgPpw0 --live (retry) | exit 1 | same NEEDS_EVIDENCE pending payload; platform corr endpoint still not ready |
| 2026-12-05 | gate prodcorr --alpha-id d5YknqzJ/Wj31Nk0d --live | exit 0 FAILED | selfcorr=1.0 >= 0.5 refusing PC quota — selfcorr endpoint returns NEEDS_EVIDENCE then falls back 1.0; PC quota not spendable |

5. [主控收尾 2026-12-05] kb-append verified-skeletons exit 1: health card submit_enabled is False（d5YknqzJ 未过 skeptic/review 全链，骨架晋升被闸，合规不绕过；corr 端点恢复补跑 selfcorr→prodcorr→robust→skeptic 后再晋升）
