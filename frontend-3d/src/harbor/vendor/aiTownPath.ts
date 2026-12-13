// Copyright (c) 2023 a16z-infra. MIT. See public/credits/harbor/ai-town.txt.
// a16z-infra/ai-town @ 9a1bd4c. convex/util/{types,geometry}.ts.
// Replace Convex validators with their TS shapes, keep the native [x,y,dx,dy,t] path.
type Point = { x: number; y: number };
type Vector = { dx: number; dy: number };
export type Path = [number, number, number, number, number][];

export type PathComponent = { position: Point; facing: Vector; t: number };

export function queryPath(p: Path, at: number): PathComponent {
  return unpackPathComponent(p[at]);
}
export function packPathComponent(p: PathComponent): [number, number, number, number, number] {
  return [p.position.x, p.position.y, p.facing.dx, p.facing.dy, p.t];
}
export function unpackPathComponent(p: [number, number, number, number, number]): PathComponent {
  return {
    position: { x: p[0], y: p[1] },
    facing: { dx: p[2], dy: p[3] },
    t: p[4],
  };
}

export function distance(p0: Point, p1: Point): number {
  const dx = p0.x - p1.x;
  const dy = p0.y - p1.y;
  return Math.sqrt(dx * dx + dy * dy);
}
export function pathOverlaps(path: Path, time: number): boolean {
  if (path.length < 2) {
    throw new Error(`Invalid path: ${JSON.stringify(path)}`);
  }
  const start = queryPath(path, 0);
  const end = queryPath(path, path.length - 1);
  return start.t <= time && time <= end.t;
}

export function pathPosition(
  path: Path,
  time: number,
): { position: Point; facing: Vector; velocity: number } {
  if (path.length < 2) {
    throw new Error(`Invalid path: ${JSON.stringify(path)}`);
  }
  const first = queryPath(path, 0);
  if (time < first.t) {
    return { position: first.position, facing: first.facing, velocity: 0 };
  }
  const last = queryPath(path, path.length - 1);
  if (last.t < time) {
    return { position: last.position, facing: last.facing, velocity: 0 };
  }
  for (let i = 0; i < path.length - 1; i++) {
    const segmentStart = queryPath(path, i);
    const segmentEnd = queryPath(path, i + 1);
    if (segmentStart.t <= time && time <= segmentEnd.t) {
      const interp = (time - segmentStart.t) / (segmentEnd.t - segmentStart.t);
      return {
        position: {
          x: segmentStart.position.x + interp * (segmentEnd.position.x - segmentStart.position.x),
          y: segmentStart.position.y + interp * (segmentEnd.position.y - segmentStart.position.y),
        },
        facing: segmentStart.facing,
        velocity:
          distance(segmentStart.position, segmentEnd.position) / (segmentEnd.t - segmentStart.t),
      };
    }
  }
  throw new Error(`Timestamp checks not exhaustive?`);
}
