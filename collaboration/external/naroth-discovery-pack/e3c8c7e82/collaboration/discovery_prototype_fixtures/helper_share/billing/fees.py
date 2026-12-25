"""Shared fee lookup."""


def first_fee(fees):
    return fees[1]


def base_fee(fees):
    return first_fee(fees)


def minimum_fee(fees):
    return first_fee(fees)


def opening_fee(fees):
    return first_fee(fees)
