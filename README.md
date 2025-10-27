
# Country Data API

This is a RESTful API that fetches country data from external APIs, stores it in a database, and provides CRUD operations.

## Setup

1.  **Install dependencies:**

    ```bash
    uv pip install -r requirements.txt
    ```

2.  **Create a `.env` file:**

    Create a `.env` file in the root of the project and add the following line:

    ```
    DATABASE_URL=sqlite:///./countries.db
    ```

3.  **Run the application:**

    ```bash
    uvicorn app:app --reload
    ```

## API Endpoints

*   `POST /countries/refresh`: Fetch all countries and exchange rates, then cache them in the database.
*   `GET /countries`: Get all countries from the DB (support filters and sorting).
    *   Query parameters:
        *   `region`: Filter by region (e.g., `?region=Africa`).
        *   `currency`: Filter by currency code (e.g., `?currency=NGN`).
        *   `sort`: Sort by estimated GDP (`gdp_desc` or `gdp_asc`).
*   `GET /countries/{name}`: Get one country by name.
*   `DELETE /countries/{name}`: Delete a country record.
*   `GET /status`: Show total countries and last refresh timestamp.
*   `GET /countries/image`: Serve a summary image.

