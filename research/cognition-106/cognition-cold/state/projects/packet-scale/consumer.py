import producer as upstream

def unpack(packet, unit):
    return packet + unit

def roundtrip(amount, unit):
    return unpack(upstream.pack(amount, unit), unit)
