"""defendet connect: find where a bank's AI systems are configured, and point them at Defendet.

    defendet connect [FOLDER]          # guided: lists what is found, connects the ones you pick
    defendet connect --check           # list only, changes nothing
    defendet connect --undo            # restores every backup

(`python -m defendet.connect` runs the same command.)

Only the address keys are ever printed or written; other values in an env file are never read out.
"""
