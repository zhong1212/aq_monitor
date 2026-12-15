# Kiem thu phan loi aq_core tren laptop. Build ra BUILD (mac dinh /tmp) vi o dia goc gan day.
CORE    := ../components/aq_core
BUILD   ?= /tmp/aq_host_build
SRC     := $(wildcard $(CORE)/src/*.c)
OBJ     := $(patsubst $(CORE)/src/%.c,$(BUILD)/%.o,$(SRC))
CFLAGS  := -std=c11 -Wall -Wextra -Wconversion -Wshadow -Wpedantic -Werror -g -O1 -I$(CORE)/include
SAN     := -fsanitize=address,undefined -fno-omit-frame-pointer -fno-sanitize-recover=all

.PHONY: test strict
test: strict $(BUILD)/test_core
	$(BUILD)/test_core

# Ma loi bien dich rieng voi co nghiem nhat (-Wconversion -Werror).
strict: $(OBJ)
$(BUILD)/%.o: $(CORE)/src/%.c $(wildcard $(CORE)/include/*.h)
	@mkdir -p $(BUILD)
	$(CC) $(CFLAGS) -c $< -o $@

# File kiem thu dung snprintf/memset nen tat -Wconversion cho rieng no.
$(BUILD)/test_core: test_core.c $(SRC) $(wildcard $(CORE)/include/*.h)
	@mkdir -p $(BUILD)
	$(CC) $(CFLAGS) -Wno-conversion -Wno-sign-conversion $(SAN) -o $@ test_core.c $(SRC)
