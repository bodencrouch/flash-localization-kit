# Contributing

This project is a public toolkit for locally owned or authorized Flash work.

Never commit source SWFs, exported text or scripts, screenshots, audio, saves, receipts from a real title, absolute local paths, credentials, or title-specific names. Keep project data under an ignored directory such as `.work/`, or outside this checkout. Public examples must be synthetic and must not be copied from a game.

Before opening a pull request, run:

```sh
python3 scripts/public_audit.py
python3 -m unittest discover -s tests -v
```

Changes to SWF parsing or evidence output need a synthetic fixture and a test that checks the failure mode as well as the successful path.
