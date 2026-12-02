# Payphone tools

Python scripts to test the telephone line devices and the Icatel TPCI payphone of MAME. They need Python 3 and nothing
else. No ROMs are included.

| Script | Use |
|---|---|
| `exchange.py` | local exchange: connects calls between emulated telephones |
| `ata.py` | connects one emulated telephone to SIP, a PBX or another `ata.py` |
| `v51.py` | the exchange side of a V5.1 interface (ETS 300 324-1), used by both |
| `csa.py` | management centre of the Icatel TPCI |
| [`eurit/`](eurit/README.md) | ISDN exchange and device tests for the Ascom Eurit 30 |

## Calls between two telephones

    python3 exchange.py 201=5001 202=5002
    mame icatel -line v51 -bitb socket.127.0.0.1:5001
    mame icatel -line v51 -bitb socket.127.0.0.1:5002

Start the exchange first, and give each copy of MAME its own `-nvram_directory` and `-cfg_directory`. The telephones
have to be installed (see below). Dial 202 on the first one and wait 4 seconds. `--charge` selects charging by reversal
of the polarity, 12 kHz pulses, or none.

## Calls over SIP

    python3 ata.py --line 5001 --sip 5071 --number 201 --proxy 127.0.0.1:5072
    python3 ata.py --line 5002 --sip 5072 --number 202 --proxy 127.0.0.1:5071

Run with two adapters. Not run: a PBX. `--password`, or the environment variable `ATA_PASSWORD`, makes it register.

## Management centre

    python3 csa.py
    mame icatel -line:exchange:rs232 null_modem -bitb socket.127.0.0.1:4455

It answers the installation and report calls of the telephone, over the modem of MAME's own exchange.

## Limits

- One port for each interface, the mapping of the signals is that of MAME's `v51` line.
- The protocols were tested only against MAME, not against real access networks.

Made with AI assistance: Claude Opus 5.5, through Claude Code, under my direction.
