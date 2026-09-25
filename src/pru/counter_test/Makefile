# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
#
# Build flags follow TI's validated am62x-sk PRU build convention, from
# open-pru/examples/rpmsg_echo_linux/firmware/am62x-sk/pruss0_pru0_fw/ti-pru-cgt/makefile
# (RPMsg-specific flags/libs removed — this firmware doesn't use RPMsg).

CGT_TI_PRU_PATH := /usr/share/ti/cgt-pru
LINKER_CMD := ../vendor/AM62x_PRU0.cmd
TARGET := counter_test.out

CFLAGS := -v3 -O2 --display_error_number --diag_wrap=off --diag_warning=225 --endian=little -g
LFLAGS := --stack_size=0x100 --heap_size=0x100 \
	-i$(CGT_TI_PRU_PATH)/lib -i$(CGT_TI_PRU_PATH)/include --library=libc.a \
	--display_error_number --diag_wrap=off --diag_warning=225 --diag_suppress=10063-D \
	--warn_sections --reread_libs

all: $(TARGET)

main.obj: main.c
	$(CGT_TI_PRU_PATH)/bin/clpru --include_path=$(CGT_TI_PRU_PATH)/include $(CFLAGS) main.c

$(TARGET): main.obj $(LINKER_CMD)
	$(CGT_TI_PRU_PATH)/bin/clpru $(CFLAGS) -z main.obj $(LINKER_CMD) $(LFLAGS) -o $(TARGET)

clean:
	rm -f *.obj *.out *.map *.pp *.xml

.PHONY: all clean
