"""Interactive rentals are additive. The study simulator and pedestrian bodies stay independent."""
from __future__ import annotations

from .map import POSTS
from .motion import Body
from .rides import PATHS, Rental, heading, offset, parked_vehicles
from .world import HarborWorld, STEP

AXLES = ((-.58, -.44), (-.58, .44), (.58, -.44), (.58, .44))


class PlayWorld(HarborWorld):
    ride: Rental | None = None
    returning_keeper = False
    bumpers: tuple[Body, ...] = ()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        path = PATHS["agency"]
        self.parked_bumpers = tuple(Body(offset(path[0], heading(path), z, x))
                                    for z, x in AXLES)
        self.update_bumpers()

    def stop(self, *, keep_seat=False):
        if self.ride and self.ride.active:
            self.ride.halt()
        super().stop(keep_seat=keep_seat)

    def update_bumpers(self):
        # Extra disks on the two axles use the existing swept pedestrian solver.
        # They are peers only, never residents, nav targets, witnesses or actors.
        if self.ride and self.ride.active and not self.ride.boat:
            if not self.bumpers:
                Body.share_space(self.player, *(person.body for person in self.people.values()))
                self.bumpers = tuple(Body(self.player.pos) for _ in AXLES)
                for person in self.people.values():
                    person.body.peers += self.bumpers
            for disc, (z, x) in zip(self.bumpers, AXLES):
                disc.pos = offset(self.player.pos, self.player.yaw, z, x)
        else:
            self.bumpers = ()
            Body.share_space(self.player, *(person.body for person in self.people.values()))
            if not self.ride or self.ride.site != "shop":
                self.player.peers += self.parked_bumpers
                for person in self.people.values():
                    person.body.peers += self.parked_bumpers

    def _player_tick(self, dt):
        if self.ride and self.ride.crossing:
            self.ride.cross(self, dt)
        elif self.ride and self.ride.active:
            self.ride.tick(self, dt)
            self.update_bumpers()
        else:
            super()._player_tick(dt)

    def _residents_tick(self):
        # Reserve only the selected resident via the normal player-priority hold.
        # Keep needs, local observation and the rest of the street clock running.
        rider = self.people[self.ride.guest] if self.ride and self.ride.guest else None
        if rider:
            rider.hold = self.tick + 3
            moving = rider.body.moving
        super()._residents_tick()
        if rider and self.ride:
            if self.ride.crossing or self.ride.active:
                rider.body.moving = moving
            if rider.id not in self.seating.occupied:
                self.ride.resident(self, rider, STEP)
            if rider.id == "bangboo":
                self.returning_keeper = True
        elif self.returning_keeper:
            keeper = self.people["bangboo"]
            if self.tick >= keeper.hold:
                home = self.map.neighbor(self.map.points["shop"], 2)
                keeper.body.plan(home)
                keeper.body.advance(STEP * 4.)
                self.returning_keeper = bool(keeper.body.steps)
                keeper.activity = "返回奇物摊" if self.returning_keeper else POSTS[keeper.id][1]

    def player_view(self):
        if self.ride and self.ride.active:
            return {**self.player.view(), "running": False, "vehicle": self.ride.key, **self.ride.motion()}
        return super().player_view()

    def view(self):
        view = super().view()
        view["parked"] = list(parked_vehicles(self))
        if self.ride:
            view["ride"] = self.ride.view(self)
        return view
