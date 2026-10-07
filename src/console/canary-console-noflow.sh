# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
#
# Installed as /etc/profile.d/canary-console-noflow.sh by console/install.sh.
# Ignore XON/XOFF on the debug UART (issue #34). With software flow control on,
# an XOFF byte arriving on the port stops output to ttyS2, and systemd then
# blocks writing its shutdown messages to the console until an XON arrives
# (see docs/troubleshooting.md). agetty turns the flags on just before it starts
# the login, so they are turned off here, in the login shell that follows.
[ "$(tty 2>/dev/null)" = /dev/ttyS2 ] && stty -ixon -ixoff
