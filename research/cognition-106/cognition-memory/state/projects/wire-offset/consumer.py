from producer import pack

def unpack(wire, offset):
    return wire + offset

def roundtrip(value, offset):
    return unpack(pack(value, offset), offset)
