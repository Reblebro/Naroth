def read_chunk(handle, mode, n):
    handle.open()
    value = handle.execute(n)
    handle.close()
    return value
