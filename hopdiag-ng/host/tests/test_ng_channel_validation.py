"""ACK-heavy and ghost-channel scoring stays downstream of frame classification."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "passive"))
import extra_stages as stages  # noqa: E402

# P-51 R2 has CRC-valid receptions on ch20 and ch53 at phases belonging to
# other channels. They remain evidence, but the checked family channels are
# the only candidates promoted to the hop ranking.
score = {20: (2, 39), 21: (60, 64), 36: (70, 78), 37: (4, 15),
         52: (62, 66), 53: (3, 38), 68: (52, 60)}
valid, other = stages.confirmed_channel_score(score, [21, 52, 36, 68])
assert set(valid) == {21, 52, 36, 68}, valid
assert set(other) == {20, 37, 53}, other
assert set(stages.channel_clusters(valid)) == {21, 52, 36, 68}
print("PASS: confirmed operational channels ranked; phase-inconsistent and adjacent receptions retained separately")
