# Eurit 30 ISDN phone

Tools to test MAME's `eurit30`, `am79c30`, `isdn_nt1` and `m37710`. No ROMs are included.

## Calls

    python3 isdn.py --port 7000
    mame eurit30 -bitb socket.127.0.0.1:7000

Dial 100 (answers and returns the sound), 101 (tone), 102 (busy) or 103 (no answer). `--call 10` calls the phone after
10 seconds, `--help` lists the rest.

## RS232

    python3 tests/atpeer.py 7013 '8:AT\r' '3:ATDT100\r'
    mame eurit30 -rs232 null_modem -bitb1 socket.127.0.0.1:7000 -bitb2 socket.127.0.0.1:7013

Set the null modem to 2400 baud. The numbers are seconds to wait before each command.

## Device tests

Each file in `tests` is a driver that prints PASS or FAIL for every check. It takes the place of the Eurit's:

    cp tests/eurit_dsctest.cpp <mame>/src/mame/skeleton/eurit.cpp
    # add "dsctest" above "eurit30" in <mame>/src/mame/mame.lst
    make SOURCES=src/mame/skeleton/eurit.cpp SUBTARGET=eurit REGENIE=1
    ./eurit dsctest -video none -sound none -nothrottle -seconds_to_run 60

| Test | Device |
|---|---|
| `eurit_dsctest` | `am79c30`, registers, line, D-channel, audio |
| `eurit_pptest` | `am79c30`, peripheral port |
| `eurit_nttest` | `isdn_nt1`, with `ntpeer.py`: start that first, add `-throttle -bitb socket.127.0.0.1:7012` |
| `eurit_uarttest` | `m37710` UARTs, UART0 connected to UART1 |

`isdn.py` was only tested against MAME.

Made with AI assistance: Claude Opus 5.5, through Claude Code, under my direction.
