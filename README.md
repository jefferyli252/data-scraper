# About the project

Data scraping web application that displays organized data from file paths.

# How it works

Reads raw HTML or file data, converts to Pandas dataframes, and displays organized data with visuals.

# How to run the project

Without Docker:

`python -m streamlit run app.py`

Run `python collector.py` in a separate terminal for automated data collection.

With Docker:

`docker compose up -d`

To stop, run `docker compose down`

## Dependencies

> Check if you have the following dependencies installed in your system. If not, please install them.
- Python virtual enviroment
- streamlit
- pandas
- plotly
- requests
- lxml

- Docker Desktop
