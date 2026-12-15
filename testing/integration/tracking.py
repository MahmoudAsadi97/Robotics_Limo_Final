"""Kinematic path replay in grid coordinates. This module has no robot interfaces."""
import math


def track(grid, points, start, goal, *, initial_yaw=0., observe=None):
    # The published classroom rectangular footprint plus padding fits this disc.
    radius = math.hypot(.161, .11) + .01
    info = grid.info
    size = info.resolution
    ox, oy = info.origin.position.x, info.origin.position.y

    def occupied(x, y):
        for row in range(math.floor((y-radius-oy)/size), math.floor((y+radius-oy)/size)+1):
            for col in range(math.floor((x-radius-ox)/size), math.floor((x+radius-ox)/size)+1):
                if not (0 <= row < info.height and 0 <= col < info.width):
                    return True
                if grid.data[row*info.width + col] != 0:
                    # Minimum distance from disc centre to the closed grid cell.
                    dx = max(ox+col*size-x, x-(ox+(col+1)*size), 0)
                    dy = max(oy+row*size-y, y-(oy+(row+1)*size), 0)
                    if math.hypot(dx,dy) <= radius:
                        return True
        return False

    x, y = start
    yaw, distance, index = initial_yaw, 0., 0
    dt = .1
    for step in range(2500):
        if occupied(x, y):
            raise ValueError(f'simulated footprint intersects an occupied or unknown cell at {(x, y)} on step {step}')
        if observe is not None:
            observe(x, y, yaw, step)
        remaining = math.hypot(goal[0]-x, goal[1]-y)
        if remaining <= .06:
            return dict(simulated_seconds=round(step*dt,1), traveled_m=round(distance,3),
                        endpoint_error_m=round(remaining,3), footprint_radius_m=round(radius,4),
                        final_xy=[x,y], final_yaw=yaw)
        while index < len(points)-1 and math.hypot(points[index].x-x, points[index].y-y) <= .15:
            index += 1
        direction = math.atan2(points[index].y-y, points[index].x-x) - yaw
        error = math.atan2(math.sin(direction), math.cos(direction))
        omega = max(-.3, min(.3, 2*error))
        velocity = min(.1, remaining) if abs(error) < .35 else 0.
        x += velocity*dt*math.cos(yaw + omega*dt/2)
        y += velocity*dt*math.sin(yaw + omega*dt/2)
        yaw += omega*dt
        distance += velocity*dt
    raise ValueError('simulated follower timed out')
