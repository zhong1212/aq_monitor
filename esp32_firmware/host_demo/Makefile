# Demo tren laptop: phan loi aq_core + fake_sensor + giao dien web cua firmware.
CORE  := ../components/aq_core
BUILD ?= /tmp/aq_host_build
SRC   := sim.c ../main/fake_sensor.c $(wildcard $(CORE)/src/*.c)
$(BUILD)/aq_sim: $(SRC) $(wildcard $(CORE)/include/*.h) ../main/fake_sensor.h
	@mkdir -p $(BUILD)
	$(CC) -std=gnu11 -O2 -Wall -Wextra -I$(CORE)/include -I../main -o $@ $(SRC) -lmosquitto
