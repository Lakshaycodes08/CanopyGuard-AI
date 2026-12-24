# paper

| File | What it is |
|---|---|
| `igarss/igarss_ieeetran.tex` | Four-page paper for IGARSS 2027 (IEEEtran, A4) |
| `main.tex` | Full manuscript with every protocol and check |
| `figs/` | Figures used by the two papers |
| `snippets/` | Text kept out of the manuscript |

`make paper` builds both. The numbers of the IGARSS paper are tested in `tests/test_paper_numbers.py`; where each number of the manuscript comes from is in `docs/claims_log.md`. Both papers state how AI assistance was used; keep that statement in line with the venue's policy.
