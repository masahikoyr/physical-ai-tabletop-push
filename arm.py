"""Planar, two-revolute-joint pushing simulator. All lengths are in metres."""
from dataclasses import dataclass
import numpy as np

DT = 0.1
STEPS = 190
L1, L2 = 0.32, 0.32
PUCK, TIP = 0.027, 0.014
TOLERANCE = 0.012
KICK_STEP = 62
KICK_M = 0.030


def norm(v):
    return float(np.linalg.norm(v))


def left(v):
    return np.array([-v[1], v[0]])


def cap(v, maximum):
    return v * min(1.0, maximum / max(norm(v), 1e-12))


def joints_for(p):
    cosine = (p @ p - L1**2 - L2**2) / (2 * L1 * L2)
    if abs(cosine) >= 1:
        raise ValueError("Initial position is outside the arm workspace")
    elbow = np.arccos(cosine)
    shoulder = np.arctan2(p[1], p[0]) - np.arctan2(L2*np.sin(elbow), L1+L2*np.cos(elbow))
    return np.array([shoulder, elbow])


def links(q):
    angles = np.cumsum(q)
    segments = np.column_stack((np.cos(angles), np.sin(angles))) * np.array([[L1], [L2]])
    return np.cumsum(segments, axis=0)


def basis(puck, goal):
    delta = goal - puck
    axis = delta / max(norm(delta), 1e-12)
    return np.column_stack((axis, left(axis)))


@dataclass
class State:
    q: np.ndarray
    puck: np.ndarray
    goal: np.ndarray

    def observe(self):
        tip = links(self.q)[1]
        frame = basis(self.puck, self.goal)
        offset = frame.T @ (tip - self.puck)
        return np.r_[offset, norm(self.goal - self.puck)]


def scene(seed):
    rng = np.random.default_rng(seed)
    puck = rng.uniform([0.22, 0.16], [0.32, 0.26])
    a = rng.uniform(-0.85, 0.8)
    axis = np.array([np.cos(a), np.sin(a)])
    goal = puck + axis * rng.uniform(0.115, 0.19)
    tip = puck - axis*rng.uniform(0.065, 0.105) + left(axis)*rng.uniform(-0.055, 0.055)
    return State(joints_for(tip), puck, goal)


def teacher(obs):
    along, side, remaining = obs
    radius = PUCK + TIP
    # Approach behind the part while aligning laterally. Push only when centred.
    alignment = np.exp(-(side / 0.013)**2)
    approach = 2.0 * (-radius - 0.011 - along)
    push = np.clip(1.5*(remaining-0.005), 0.0, 0.023)
    forward = (1-alignment)*approach + alignment*max(push, 1.3*(-radius-along))
    return cap(np.array([forward, -2.4*side]), 0.048)


def advance(state, local_velocity):
    elbow, tip = links(state.q)
    world = basis(state.puck, state.goal) @ cap(local_velocity, 0.048)
    jac = np.column_stack((left(tip), left(tip-elbow)))
    # Damped least squares maps tool velocity to joint rates.
    dq = jac.T @ np.linalg.solve(jac @ jac.T + (0.007**2)*np.eye(2), world)
    state.q = state.q + DT*np.clip(dq, -1.25, 1.25)
    new_tip = links(state.q)[1]
    delta = state.puck - new_tip
    distance = norm(delta)
    overlap = PUCK + TIP - distance
    if overlap > 0:
        state.puck = state.puck + overlap * delta / max(distance, 1e-12)
    return overlap > 1e-9


def rollout(seed, policy, kick=False, replay=None):
    state = scene(seed)
    rows = []
    history = []
    initial_frame = basis(state.puck, state.goal)
    for i in range(STEPS):
        if kick and i == KICK_STEP:
            state.puck = state.puck + KICK_M * initial_frame[:, 1]
        obs = state.observe()
        frame = basis(state.puck, state.goal)
        if replay is None:
            command = np.asarray(policy(obs))
            world = frame @ command
        else:
            world = replay[i]
            command = frame.T @ world
        history.append(world)
        # Rows describe the state immediately before each command. Append terminal state below.
        row = [i*DT, *state.q, *state.puck, *state.goal, *obs, *command]
        contact = advance(state, command)
        rows.append(row+[int(contact)])
    obs = state.observe()
    rows.append([STEPS*DT,*state.q,*state.puck,*state.goal,*obs,0,0,0])
    return np.array(rows), np.array(history)
