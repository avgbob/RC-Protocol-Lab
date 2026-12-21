# Historical validation

A048 is a negative control. The preserved A048 bytes have only four distinct meaningful A0 packet values among 917 frames, while receiver tails vary. The original whole-buffer algorithm falsely relies on identical replay tails; the corrected engine refuses to call repeated A0 values a valid alignment. This is not a genuine two-receiver synchronized capture and provides no ground-truth offset. No independent physical positive control has been identified in the inspected fixtures.
