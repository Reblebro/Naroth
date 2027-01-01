def hidden_t_strconcat():
    return "a" + "b"


def hidden_t_bool(x, y):
    return x and y


def hidden_t_int(x):
    return x + 1


def hidden_t_method(s):
    return s.lower()


def hidden_t_varname(a, b):
    x = a + 1
    y = b + 2
    return x


def hidden_t_argorder_helper(a, b):
    return a - b


def hidden_t_argorder(x, y):
    return hidden_t_argorder_helper(x, y)


def hidden_t_arith(a, b):
    return a + b


def hidden_t_index(items):
    return items[0]
