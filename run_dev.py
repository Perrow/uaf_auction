"""Start the development server with all application routes registered."""

from application import get_application

app = get_application()

if __name__ == "__main__":
    app.run(debug=True)
