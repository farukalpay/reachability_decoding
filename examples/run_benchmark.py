"""Run the built-in decoding-control benchmark."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from reachability_guided_decoding import BenchmarkRunner, ReachabilityEngine, json_object_spec


def main() -> None:
    spec = json_object_spec()
    engine = ReachabilityEngine(spec.grammar)
    runner = BenchmarkRunner(engine=engine, model_factory=spec.model, trials=20)

    for result in runner.run():
        print(result)


if __name__ == "__main__":
    main()
