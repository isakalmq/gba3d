import unittest

import roles as RO


class RolesTest(unittest.TestCase):
    def test_a_role_splits_into_kinds_and_directions(self):
        self.assertEqual(RO.parts("corner_out_se+lip_n"), [("corner_out", "se"), ("lip", "n")])
        self.assertEqual(RO.parts("flat"), [("flat", "")])
        self.assertEqual(RO.parts(None), [])
        self.assertEqual(RO.directions("ledge_s+ledge_w+lip_n", "ledge"), {"s", "w"})

    def test_a_surface_counts_every_part_wherever_it_stands(self):
        for role, surface in {
            None: RO.GROUND,
            "flat": RO.GROUND,
            "ledge_s": RO.GROUND,
            "door_s": RO.FACE,
            "lip_n": RO.LIP,
            "flat+lip_n": RO.LIP,
            "lip_n+face_e": RO.FACE,
            "lip_n+corner_in_se": RO.CORNER,
        }.items():
            with self.subTest(role=role):
                self.assertEqual(RO.surface_class(role), surface)
                self.assertEqual(RO.is_cliff(role), surface != RO.GROUND)

    def test_a_bank_to_the_north_is_a_lip_over_land(self):
        self.assertEqual(RO.over("bank_n", wet=True), "flat")
        self.assertEqual(RO.over("bank_n", wet=False), "lip_n")
        for role in (None, "flat", "lip_n", "face_s"):
            self.assertEqual(RO.over(role, wet=True), role)


if __name__ == "__main__":
    unittest.main()
