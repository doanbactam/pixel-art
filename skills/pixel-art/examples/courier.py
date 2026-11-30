"""Original 32×32 courier. Compare pose, values and final at 1×."""
from kit.construct import Figure, Light, Region

PALETTE = {
    "o": "#252435", "s": "#5b5062", "j": "#426981", "k": "#74a0a4",
    "f": "#d68a64", "h": "#f4ba8c", "c": "#9a5f4f", "t": "#bb7b45",
    "g": "#e5a35c", "p": "#f7e8c2",
}

RAMPS = {
    "coat": ("k", "j", "s", "o"),
    "boots": ("s", "s", "o", "o"),
    "skin": ("h", "h", "f", "c"),
    "leather": ("g", "t", "c", "o"),
    "paper": ("p", "p", "g", "c"),
}

REGIONS = [
    Region("far boot", "boots", ((11, 22), (15, 22), (15, 28), (10, 28)), groups=("coat",)),
    Region("near boot", "boots", ((17, 22), (22, 21), (23, 29), (17, 29)), groups=("coat",)),
    Region("coat", "coat", ((10, 11), (18, 10), (23, 14), (22, 22), (10, 24), (8, 20)), groups=("coat",)),
    Region("head", "skin", ((12, 5), (18, 4), (20, 7), (21, 9), (18, 12), (12, 11)), cast=(1, 1)),
    Region("cap", "coat", ((11, 5), (12, 3), (18, 2), (21, 5), (23, 6), (22, 7), (11, 7)), line="shade"),
    Region("bag", "leather", ((7, 16), (11, 16), (12, 21), (11, 24), (6, 23), (5, 21))),
    Region("far sleeve", "coat", ((18, 13), (21, 13), (22, 16), (20, 19), (16, 17)), groups=("coat",)),
    Region("letter", "paper", ((18, 15), (24, 13), (26, 17), (21, 19)), line="shade", volume=0),
    Region("near sleeve", "coat", ((11, 13), (14, 13), (17, 17), (20, 17), (20, 20), (15, 20), (11, 18))),
    Region("hand", "skin", ((19, 17), (21, 16), (22, 18), (20, 19)), line="shade"),
]

OPS = [
    ("line", "t", [(12, 12), (11, 15), (9, 18)]),
    ("line", "g", [(7, 18), (9, 18)]),
    ("px", "o", [(16, 8), (19, 8)]),
    ("px", "c", [(17, 10)]),
    ("line", "g", [(22, 16), (24, 15)]),
    ("px", "k", [(12, 14), (13, 15)]),
]


def figure() -> Figure:
    return Figure((32, 32), PALETTE, RAMPS, REGIONS, Light(local_weight=0.12), OPS)
