def write(slot, mode, count):
    slot.acquire()
    data = slot.work(count)
    slot.release()
    return data

def unrelated(x):
    return x * 2
