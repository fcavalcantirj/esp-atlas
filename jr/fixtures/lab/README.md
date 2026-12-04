Lab capture fixtures for jr/lab/verdict.py and jr/lab/run.py.

- `cardputer-adv-*.log`: the S0 spike's real captures on the lab's Cardputer-ADV, 2026-11-30, 30 s at 115200 over its
  USB-serial-JTAG: Launcher 2.8.0 booting clean, Bruce 1.17 booting clean (its own config dump included: factory
  defaults only), and Bruce with 64 KiB of the app zeroed (705 `rst:` lines in 30 s, 323,584 bytes).
- `*_synthetic.log`: hand-written in the ESP-ROM's own line formats for the cases the rig did not produce (a panic,
  silence).
