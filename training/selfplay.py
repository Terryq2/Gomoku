"""On-policy self-play with a learned baseline and terminal returns."""
from pathlib import Path
from tempfile import NamedTemporaryFile

import torch
from torch.distributions import Categorical

from board import Board
from stones import Stone
from .network import FORMAT, SIZE, PolicyValue, encode, read_checkpoint


@torch.no_grad()
def episode(net):
    board = Board(SIZE)
    states, actions, players = [], [], []
    winner = Stone.EMPTY
    for _ in range(SIZE * SIZE):
        state = encode(board)
        logits, _ = net(state.unsqueeze(0))
        action = Categorical(logits=logits).sample().item()
        x, y = action % SIZE, action // SIZE
        player = board.current_player
        if not board.place(x, y):
            raise RuntimeError("Sampled an illegal action")
        states.append(state)
        actions.append(action)
        players.append(player)
        if board.check_win(x, y, player):
            winner = player
            break
    # The two players get opposite rewards. A draw pays zero to both.
    returns = [float(winner * player) for player in players]
    return torch.stack(states), torch.tensor(actions), torch.tensor(returns)


def update(net, optimizer, games):
    """Collect a fresh batch, accumulate gradients, then take one policy step."""
    episodes = [episode(net) for _ in range(games)]
    states, actions, returns = [torch.cat(parts) for parts in zip(*episodes)]
    optimizer.zero_grad()
    loss_total = 0.0
    for start in range(0, len(actions), 64):
        sl = slice(start, start + 64)
        logits, values = net(states[sl])
        policy = Categorical(logits=logits)
        advantage = returns[sl] - values
        actor = -policy.log_prob(actions[sl]) * advantage.detach()
        critic = advantage.square()
        loss = (actor + 0.5 * critic - 0.01 * policy.entropy()).sum() / len(actions)
        loss.backward()
        loss_total += loss.item()
    torch.nn.utils.clip_grad_norm_(net.parameters(), 1.0, error_if_nonfinite=True)
    optimizer.step()
    draws = sum(r[-1].item() == 0 for _, _, r in episodes)
    return dict(loss=loss_total, plies=len(actions), draws=draws)


def save(path, checkpoint):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
        temp_path = Path(temporary.name)
    try:
        torch.save(checkpoint, temp_path)
        temp_path.replace(path)
    finally:
        temp_path.unlink(missing_ok=True)


def train(path, updates, games, seed=42, resume=False):
    path = Path(path)
    if min(updates, games) < 1:
        raise ValueError("Updates and games must be positive")
    if path.exists() and not resume:
        raise FileExistsError("Checkpoint exists. Use --resume or a new path.")
    torch.set_num_threads(1)
    torch.manual_seed(seed)
    net = PolicyValue()
    optimizer = torch.optim.AdamW(net.parameters(), lr=0.001)
    step = played = 0
    if resume:
        data = read_checkpoint(path)
        net.load_state_dict(data["model"])
        optimizer.load_state_dict(data["optimizer"])
        step, played = data["step"], data["played"]
        torch.set_rng_state(data["rng"])

    for _ in range(updates):
        metrics = update(net, optimizer, games)
        step += 1
        played += games
        save(path, dict(format=FORMAT, size=SIZE, step=step, played=played,
                        model=net.state_dict(), optimizer=optimizer.state_dict(),
                        rng=torch.get_rng_state()))
        print(f"Update {step}   total games {played}   batch plies {metrics['plies']}   "
              f"draws {metrics['draws']}/{games}   loss {metrics['loss']:.5f}", flush=True)
