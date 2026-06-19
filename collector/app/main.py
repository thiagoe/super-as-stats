from app import patches
from app.runtime import CollectorRuntime


def main() -> None:
    patches.apply()
    CollectorRuntime().run()


if __name__ == "__main__":
    main()
