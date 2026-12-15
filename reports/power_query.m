// ============================================================================
// Power Query (M) Scripts for Live Weather & Air Quality Monitor
// ============================================================================
// Setup on Windows Power BI Desktop:
// 1. Create a Power Query Parameter named: DataFolderPath (Type: Text)
//    Example value: "C:\weather-air-monitor\data\processed\powerbi"
// 2. Create a Blank Query for each section below and paste its M code into
//    the Advanced Editor.
// 3. Name each query exactly as indicated (e.g., cities, date_dimension, etc.).
// ============================================================================

// --- Query: DataFolderPath (Parameter) ---
"C:\weather-air-monitor\data\processed\powerbi" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]

// --- Query: cities ---
let
    Source = Csv.Document(
        File.Contents(DataFolderPath & "\cities.csv"),
        [Delimiter=",", Columns=8, Encoding=65001, QuoteStyle=QuoteStyle.Csv]
    ),
    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    TypedTable = Table.TransformColumnTypes(
        PromotedHeaders,
        {
            {"city_id", Int64.Type},
            {"city", type text},
            {"country", type text},
            {"region", type text},
            {"latitude", type number},
            {"longitude", type number},
            {"timezone", type text},
            {"created_at_utc", type datetimezone}
        },
        "en-US"
    )
in
    TypedTable

// --- Query: date_dimension ---
let
    Source = Csv.Document(
        File.Contents(DataFolderPath & "\date_dimension.csv"),
        [Delimiter=",", Columns=14, Encoding=65001, QuoteStyle=QuoteStyle.Csv]
    ),
    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    TypedTable = Table.TransformColumnTypes(
        PromotedHeaders,
        {
            {"date_key", Int64.Type},
            {"date", type date},
            {"year", Int64.Type},
            {"quarter", type text},
            {"quarter_num", Int64.Type},
            {"month", Int64.Type},
            {"month_name", type text},
            {"month_short", type text},
            {"year_month", type text},
            {"day", Int64.Type},
            {"day_of_week", Int64.Type},
            {"day_name", type text},
            {"is_weekend", Int64.Type},
            {"week_of_year", Int64.Type}
        },
        "en-US"
    )
in
    TypedTable

// --- Query: weather_readings ---
let
    Source = Csv.Document(
        File.Contents(DataFolderPath & "\weather_readings.csv"),
        [Delimiter=",", Columns=18, Encoding=65001, QuoteStyle=QuoteStyle.Csv]
    ),
    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    TypedTable = Table.TransformColumnTypes(
        PromotedHeaders,
        {
            {"reading_id", Int64.Type},
            {"city_id", Int64.Type},
            {"city", type text},
            {"country", type text},
            {"observation_time_utc", type datetimezone},
            {"temperature_c", type number},
            {"relative_humidity_pct", type number},
            {"precipitation_mm", type number},
            {"rain_mm", type number},
            {"wind_speed_kmh", type number},
            {"wind_direction_deg", type number},
            {"weather_code", Int64.Type},
            {"record_type", type text},
            {"ingested_at_utc", type datetimezone},
            {"date_utc", type date},
            {"date_key", Int64.Type},
            {"hour_utc", Int64.Type},
            {"weather_description", type text}
        },
        "en-US"
    )
in
    TypedTable

// --- Query: air_quality_readings ---
let
    Source = Csv.Document(
        File.Contents(DataFolderPath & "\air_quality_readings.csv"),
        [Delimiter=",", Columns=19, Encoding=65001, QuoteStyle=QuoteStyle.Csv]
    ),
    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    TypedTable = Table.TransformColumnTypes(
        PromotedHeaders,
        {
            {"reading_id", Int64.Type},
            {"city_id", Int64.Type},
            {"city", type text},
            {"country", type text},
            {"observation_time_utc", type datetimezone},
            {"pm2_5", type number},
            {"pm10", type number},
            {"european_aqi", type number},
            {"us_aqi", type number},
            {"nitrogen_dioxide", type number},
            {"ozone", type number},
            {"carbon_monoxide", type number},
            {"record_type", type text},
            {"ingested_at_utc", type datetimezone},
            {"date_utc", type date},
            {"date_key", Int64.Type},
            {"hour_utc", Int64.Type},
            {"us_aqi_category", type text},
            {"european_aqi_category", type text}
        },
        "en-US"
    )
in
    TypedTable

// --- Query: forecast ---
let
    Source = Csv.Document(
        File.Contents(DataFolderPath & "\forecast.csv"),
        [Delimiter=",", Columns=20, Encoding=65001, QuoteStyle=QuoteStyle.Csv]
    ),
    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    TypedTable = Table.TransformColumnTypes(
        PromotedHeaders,
        {
            {"forecast_id", Int64.Type},
            {"city_id", Int64.Type},
            {"city", type text},
            {"country", type text},
            {"forecast_time_utc", type datetimezone},
            {"forecast_generated_at_utc", type datetimezone},
            {"forecast_temperature_c", type number},
            {"forecast_humidity_pct", type number},
            {"forecast_precipitation_mm", type number},
            {"forecast_rain_mm", type number},
            {"forecast_wind_speed_kmh", type number},
            {"forecast_wind_direction_deg", type number},
            {"forecast_weather_code", Int64.Type},
            {"actual_temperature_c", type number},
            {"temperature_error_c", type number},
            {"abs_temperature_error_c", type number},
            {"ingested_at_utc", type datetimezone},
            {"date_utc", type date},
            {"date_key", Int64.Type},
            {"hour_utc", Int64.Type}
        },
        "en-US"
    )
in
    TypedTable

// --- Query: alerts ---
let
    Source = Csv.Document(
        File.Contents(DataFolderPath & "\alerts.csv"),
        [Delimiter=",", Columns=13, Encoding=65001, QuoteStyle=QuoteStyle.Csv]
    ),
    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    TypedTable = Table.TransformColumnTypes(
        PromotedHeaders,
        {
            {"alert_id", Int64.Type},
            {"city_id", Int64.Type},
            {"city", type text},
            {"country", type text},
            {"metric", type text},
            {"current_value", type number},
            {"threshold", type number},
            {"severity", type text},
            {"timestamp_utc", type datetimezone},
            {"status", type text},
            {"resolved_at_utc", type datetimezone},
            {"date_key", Int64.Type},
            {"date_utc", type date}
        },
        "en-US"
    )
in
    TypedTable

// --- Query: ingestion_runs ---
let
    Source = Csv.Document(
        File.Contents(DataFolderPath & "\ingestion_runs.csv"),
        [Delimiter=",", Columns=8, Encoding=65001, QuoteStyle=QuoteStyle.Csv]
    ),
    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    TypedTable = Table.TransformColumnTypes(
        PromotedHeaders,
        {
            {"run_id", Int64.Type},
            {"start_time_utc", type datetimezone},
            {"end_time_utc", type datetimezone},
            {"successful_cities", Int64.Type},
            {"failed_cities", Int64.Type},
            {"rows_inserted", Int64.Type},
            {"status", type text},
            {"notes", type text}
        },
        "en-US"
    )
in
    TypedTable
