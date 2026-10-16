# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Nimmo Smith Technologies Limited
#
# Same build convention as src/pru/counter_test/Makefile. One firmware per sampling rate (issue #31): the period is a
# compile-time constant, in iterations of the calibrated 40 ns delay loop (see main.c). camera_trigger.out is 5 Hz; the
# slower rates are camera_trigger_<tag>.out with the tags below, chosen by canary/hardware.py from the rate.

CGT_TI_PRU_PATH := /usr/share/ti/cgt-pru
LINKER_CMD := ../vendor/AM62x_PRU0.cmd
TARGET := camera_trigger.out

# 0.1 Hz has no firmware of its own: the camera delivers no frames once its trigger period passes about 5 s (bench test
# 2026-10-16), so canary/hardware.py samples at 0.1 Hz by keeping every fifth frame of the 0.5 Hz trigger.
# tag: period / 40 ns
ITER_1hz := 25000000
ITER_0p5hz := 50000000
RATE_TAGS := 1hz 0p5hz
RATE_TARGETS := $(foreach t,$(RATE_TAGS),camera_trigger_$(t).out)

CFLAGS := -v3 -O2 --display_error_number --diag_wrap=off --diag_warning=225 --endian=little -g
LFLAGS := --stack_size=0x100 --heap_size=0x100 \
	-i$(CGT_TI_PRU_PATH)/lib -i$(CGT_TI_PRU_PATH)/include --library=libc.a \
	--display_error_number --diag_wrap=off --diag_warning=225 --diag_suppress=10063-D \
	--warn_sections --reread_libs

all: $(TARGET) $(RATE_TARGETS)

main.obj: main.c
	$(CGT_TI_PRU_PATH)/bin/clpru --include_path=$(CGT_TI_PRU_PATH)/include $(CFLAGS) main.c

$(TARGET): main.obj $(LINKER_CMD)
	$(CGT_TI_PRU_PATH)/bin/clpru $(CFLAGS) -z main.obj $(LINKER_CMD) $(LFLAGS) -o $(TARGET)

obj_%.obj: main.c
	$(CGT_TI_PRU_PATH)/bin/clpru --include_path=$(CGT_TI_PRU_PATH)/include $(CFLAGS) -DPULSE_PERIOD_ITERATIONS=$(ITER_$*)u --output_file=$@ main.c

camera_trigger_%.out: obj_%.obj $(LINKER_CMD)
	$(CGT_TI_PRU_PATH)/bin/clpru $(CFLAGS) -z $< $(LINKER_CMD) $(LFLAGS) -o $@

clean:
	rm -f *.obj *.out *.map *.pp *.xml

.PHONY: all clean
