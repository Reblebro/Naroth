def render(ticket, mode, size):
    ticket.claim()
    result = ticket.use(size)
    ticket.mark()
    ticket.drop()
    return result
