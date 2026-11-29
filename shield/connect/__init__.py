"""shield connect: find where a bank's AI systems are configured, and point them at the shield.

    shield connect [FOLDER]          # guided: lists what is found, connects the ones you pick
    shield connect --check           # list only, changes nothing
    shield connect --undo            # restores every backup

(`python -m shield.connect` runs the same command.)

Only the address keys are ever printed or written; other values in an env file are never read out.
"""
