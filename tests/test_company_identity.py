"""Regression tests: corporate identity must be unique within a generated world.

Measured defect (2026-12-02): ``generate_company_name`` drew independently from
28 prefixes x 20 suffixes (560 combinations). ``_generate_corporate_network``
draws 11 names, so the world generator had roughly a 10 % chance per world of
emitting the same company name twice. Because every downstream consumer keys
companies by ``name`` alone (``Computer.company_name``, merger rewrites in
``world_sim``), a collision silently binds servers of one company to another
company's record. ``test_financial_company_internal_servers_have_encrypter``
exposed it: a FINANCIAL internal server sharing its name with a later GENERAL
company loses its Encrypter in the eyes of every name lookup.

Negative control: ``test_naive_draw_does_collide`` proves the raw generator is
capable of producing the duplicate this suite guards against, so a green run is
not merely a suite that cannot fail.
"""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import random

from core import world_generator
from core.game_state import Company, CompanyType, GameState
from core.name_generator import COMPANY_PREFIXES, COMPANY_SUFFIXES
from core.world_generator import generate_world
from core.world_sim import WorldSimulator


class TestCompanyNameVocabulary:
    def test_vocabulary_is_large_enough_for_corporate_world(self):
        """11 draws from a 560-name space is a ~10% collision risk; guard the space size."""
        space = len(COMPANY_PREFIXES) * len(COMPANY_SUFFIXES)
        assert space >= 1500, f"company name space is only {space}"

    def test_naive_draw_does_collide(self):
        """Negative control: unguarded 11-draw samples DO repeat within 500 worlds."""
        rng = random.Random(20261202)
        collided = 0
        naive = lambda: f"{rng.choice(COMPANY_PREFIXES)} {rng.choice(COMPANY_SUFFIXES)}"  # noqa: E731
        for _ in range(500):
            names = [naive() for _ in range(11)]
            if len(names) != len(set(names)):
                collided += 1
        assert collided > 0, "negative control failed: naive draws never collided, test is vacuous"


class TestGenerateWorldCompanyIdentity:
    def test_no_duplicate_company_names_across_many_seeded_worlds(self):
        names_seen = set()
        for seed in range(120):
            state = GameState()
            generate_world(state, rng=random.Random(seed))
            names = [c.name for c in state.world.companies]
            assert len(names) == len(set(names)), f"duplicate company name (seed {seed}): {names}"
            names_seen.update(names)
        assert len(names_seen) > 500, f"aggregate population unexpectedly small: {len(names_seen)}"

    def test_generator_guard_defeats_a_forced_duplicate_name(self):
        """Even if the name generator returns one constant, the world stays unambiguous."""
        state = GameState()
        original = world_generator.generate_company_name
        world_generator.generate_company_name = lambda rng=None: "Collision Corp"
        try:
            generate_world(state, rng=random.Random(1))
        finally:
            world_generator.generate_company_name = original

        names = [c.name for c in state.world.companies]
        assert len(names) == 11
        assert len(names) == len(set(names)), f"forced-collision world still produced duplicates: {names}"

    def test_each_server_owner_resolves_to_exactly_one_company(self):
        state = GameState()
        generate_world(state, rng=random.Random(11))
        owners = {}
        for comp in state.computers.values():
            owners.setdefault(comp.company_name, 0)
            owners[comp.company_name] += 1
        for company in state.world.companies:
            assert owners.get(company.name, 0) >= 1, f"{company.name} has no servers bound to it"


class TestPersonIdentity:
    """Person names are an identity key too: `Record.name` and mission
    `completion_b` address a record by name, and the rankings list keyed on it.
    Measured 2026-12-02: 27/50 generated worlds contained a duplicate person name,
    which let a record mission name one person and edit another's record."""

    def test_person_names_are_unique_within_a_world(self):
        for seed in range(30):
            state = GameState()
            generate_world(state, rng=random.Random(seed))
            names = [p.name for p in state.world.people]
            dupes = {n for n in names if names.count(n) > 1}
            assert dupes == set(), f"duplicate person names (seed {seed}): {sorted(dupes)[:5]}"

    def test_every_record_bank_name_is_unique(self):
        from core import constants as C

        state = GameState()
        generate_world(state, rng=random.Random(3))
        for ip in (C.IP_ACADEMICDATABASE, C.IP_GLOBALCRIMINALDATABASE,
                   C.IP_SOCIALSECURITYDATABASE, C.IP_CENTRALMEDICALDATABASE):
            bank = state.computers[ip].recordbank
            names = [r.name for r in bank]
            assert len(names) == len(set(names)), f"{ip} has duplicate record names"

    def test_naive_person_draws_do_collide(self):
        """Negative control: raw draws from the same vocab DO repeat, so the guard matters.

        One 75-draw batch can come out clean (~30% of the time), so this samples
        several batches and requires at least one collision — a single-seed
        assertion would itself be the flake it is meant to prevent.
        """
        from core.name_generator import FIRST_NAMES, LAST_NAMES

        collided = 0
        for seed in range(20):
            rng = random.Random(seed)
            names = [f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}" for _ in range(75)]
            if len(names) != len(set(names)):
                collided += 1
        assert collided > 0, "negative control failed: 20 batches of 75 raw draws never collided"


class TestMergePreservesCompanyIdentity:
    def test_merge_renames_and_rebinds_servers(self):
        state = GameState()
        a = Company(name="Apex Systems", company_type=CompanyType.FINANCIAL)
        b = Company(name="Vertex Labs", company_type=CompanyType.GENERAL)
        state.world.companies = [a, b]
        from core.game_state import Computer, NodeType

        si = Computer(ip="10.0.0.1", name="Apex Internal", company_name="Apex Systems", computer_type=NodeType.INTERNAL_SRV)
        bi = Computer(ip="10.0.0.2", name="Vertex Internal", company_name="Vertex Labs", computer_type=NodeType.INTERNAL_SRV)
        state.computers = {si.ip: si, bi.ip: bi}

        merged = WorldSimulator()._try_corporate_merger(state, random.Random(3))
        assert merged, "merge did not fire"
        assert len(state.world.companies) == 1
        survivor = state.world.companies[0]
        assert si.company_name == survivor.name
        assert bi.company_name == survivor.name

    def test_merge_name_never_collides_with_a_survivor(self):
        """A third company already named '<a>-<b> Group' must not be shadowed by the merge."""
        state = GameState()
        a = Company(name="Apex Systems")
        b = Company(name="Vertex Labs")
        clash = Company(name="Apex Systems-Vertex Labs Group")
        state.world.companies = [a, b, clash]

        merged = WorldSimulator()._try_corporate_merger(state, rng=random.Random(3), pair=(a, b))
        assert merged
        names = [c.name for c in state.world.companies]
        assert len(names) == len(set(names)), f"merge created a duplicate name: {names}"
        assert clash.name in names
        assert state.world.companies[0].name != clash.name
