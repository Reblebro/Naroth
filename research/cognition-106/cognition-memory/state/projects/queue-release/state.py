def decide(waiting, threshold):
    if waiting > threshold:
        return 'dispatch'
    return 'hold'
