"""Location-based matching only; semantic adjudication is a separate concern."""
from dataclasses import dataclass

from evals.datasets.schema import ExpectedFinding
from pr_sentinel.domain.models import Finding


@dataclass(frozen=True)
class Counts:
    true_positives: int
    false_positives: int
    false_negatives: int

    @property
    def precision(self) -> float | None:
        # TODO: Implement this method.
        raise NotImplementedError


    @property
    def recall(self) -> float | None:
        # TODO: Implement this method.
        raise NotImplementedError


def score_locations(findings: tuple[Finding, ...],
                    labels: tuple[ExpectedFinding, ...]) -> Counts:
    # TODO: Implement this method.
    raise NotImplementedError
