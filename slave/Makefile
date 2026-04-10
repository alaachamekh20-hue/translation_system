CC      = gcc
CFLAGS  = -Wall -Wextra -pthread -O2
LDFLAGS = -lcurl
TARGET  = slave_worker
SRCS    = worker.c translator.c protocol.c
OBJS    = $(SRCS:.c=.o)

.PHONY: all clean

all: $(TARGET)

$(TARGET): $(OBJS)
	$(CC) $(CFLAGS) -o $@ $^ $(LDFLAGS)

%.o: %.c
	$(CC) $(CFLAGS) -c -o $@ $<

clean:
	rm -f $(OBJS) $(TARGET)
