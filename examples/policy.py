"""Protocol example only: retain existing command references, not a solving policy."""


class HoldPolicy:
    def bind_environment(self, environment):
        self.environment = environment

    def reset(self, description):
        task_meta = description.get("task")
        if (
            isinstance(task_meta, dict)
            and task_meta.get("action", {}).get("field") != "targets"
        ):
            raise ValueError("This example requires the current targets contract")
        # Nominal policies can read declared robot resources here:
        # files = self.environment.model_files()["files"]
        # robot = self.environment.read_model("/model/robot.urdf")

    def act(self, observation):
        return {
            "action": {"targets": {}},
            "steps": 1,
            "reasoning": "Protocol check: retain current command references",
        }


Policy = HoldPolicy


def create():
    return HoldPolicy()
