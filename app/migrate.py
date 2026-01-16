from app.models import Base
from app.db import make_engine
from app.config import DB_URL

def main():
    engine = make_engine(DB_URL)
    Base.metadata.create_all(engine)
    print("OK: tables created")

if __name__ == "__main__":
    main()
