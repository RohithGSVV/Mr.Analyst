from db import init

if __name__ == "__main__":
    init(refresh=True)
    print("Source catalog synchronized.")
