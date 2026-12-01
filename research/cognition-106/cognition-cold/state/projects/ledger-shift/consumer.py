from producer import pack as transform

def unpack(stored, shift):
    return stored - shift

def roundtrip(raw, shift):
    return unpack(transform(raw, shift), shift)
