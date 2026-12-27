"""gens.consumers -- how a big integer or byte string is assembled from a word
stream. The same generator feeds Java, CPython, GMP, PARI, Maple and LIP, and
each packs words differently; a hypothesis names (generator, seeding, consumer)."""
