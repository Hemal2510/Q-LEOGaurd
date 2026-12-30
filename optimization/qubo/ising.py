"""Independent Ising substitution for the upper-triangular QUBO convention."""

from fractions import Fraction


def to_ising(offset, coefficients, size):
    constant = Fraction(offset)
    z = [Fraction() for _ in range(size)]
    zz = {}
    for (i, j), coefficient in coefficients.items():
        coefficient = Fraction(coefficient)
        if i == j:
            constant += coefficient / 2
            z[i] -= coefficient / 2
        else:
            constant += coefficient / 4
            z[i] -= coefficient / 4
            z[j] -= coefficient / 4
            zz[i, j] = coefficient / 4
    return constant, tuple(z), zz


def ising_energy(ising, bits):
    constant, z, zz = ising
    spins = tuple(1 - 2 * bit for bit in bits)
    return (constant + sum(h * s for h, s in zip(z, spins, strict=True))
            + sum(j * spins[a] * spins[b] for (a, b), j in zz.items()))
