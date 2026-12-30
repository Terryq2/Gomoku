"""Small CPU policy/value network for 15x15 exact-five Gomoku."""
import torch
from torch import nn

SIZE = 15
FORMAT = "gomoku-policy-value-v1"


def encode(board):
    """Binary planes for the player to move and the opponent."""
    if board.board_size != SIZE:
        raise ValueError(f"Expected a {SIZE}x{SIZE} board")
    cells = torch.tensor(board.board, dtype=torch.int8)
    player = int(board.current_player)
    return torch.stack((cells == player, cells == -player)).float()


class PolicyValue(nn.Module):
    def __init__(self):
        super().__init__()
        self.features = nn.Sequential(
            nn.Conv2d(2, 32, 3, padding=1), nn.ReLU(),
            nn.Conv2d(32, 32, 3, padding=1), nn.ReLU(),
            nn.Conv2d(32, 32, 3, padding=1), nn.ReLU(),
        )
        self.policy = nn.Conv2d(32, 1, 1)
        self.value = nn.Sequential(
            nn.Conv2d(32, 4, 1), nn.ReLU(), nn.Flatten(),
            nn.Linear(4 * SIZE * SIZE, 1), nn.Tanh(),
        )

    def forward(self, states):
        features = self.features(states)
        logits = self.policy(features).flatten(1)
        occupied = states.bool().any(dim=1).flatten(1)
        return logits.masked_fill(occupied, -torch.inf), self.value(features).squeeze(1)


def read_checkpoint(path):
    data = torch.load(path, map_location="cpu", weights_only=True)
    if data.get("format") != FORMAT or data.get("size") != SIZE:
        raise ValueError("Incompatible policy checkpoint")
    return data


def load_policy(path):
    """Load a deterministic tournament player."""
    torch.set_num_threads(1)
    net = PolicyValue()
    net.load_state_dict(read_checkpoint(path)["model"])
    net.eval()

    @torch.no_grad()
    def choose(board):
        logits, _ = net(encode(board).unsqueeze(0))
        if not torch.isfinite(logits).any():
            raise ValueError("No legal action")
        action = logits.argmax().item()
        return action % SIZE, action // SIZE

    return choose
