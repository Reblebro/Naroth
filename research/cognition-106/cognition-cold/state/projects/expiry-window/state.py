def phase(tick, deadline):
    return 'open' if tick <= deadline else 'closed'
