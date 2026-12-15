// ============================================================================
// Enterprise Power Query (M) Templates
// Supports Parameterized PostgreSQL Warehouse OR Local Gold CSV Datasets
// ============================================================================

// Parameter: SourceMode ("PostgreSQL" or "CSV")
"PostgreSQL" meta [IsParameterQuery=true, List={"PostgreSQL", "CSV"}, DefaultValue="PostgreSQL", Type="Text", IsParameterQueryRequired=true]

// Parameter: PostgresServer ("localhost:5433" local Docker or RDS endpoint)
"localhost:5433" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]

// Parameter: PostgresDatabase
"weather_intelligence" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]

// Parameter: CsvFolderPath (Windows path to powerbi/datasets/)
"C:\weather-intelligence-platform\powerbi\datasets" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]

// --- Shared Loader Helper Query: LoadTable(SchemaName, TableName) ---
(SchemaName as text, TableName as text) as table =>
let
    Output =
        if SourceMode = "PostgreSQL" then
            let
                Db = PostgreSQL.Database(PostgresServer, PostgresDatabase),
                Tbl = Db{[Schema=SchemaName, Item=TableName]}[Data]
            in
                Tbl
        else
            let
                Raw = Csv.Document(File.Contents(CsvFolderPath & "\" & TableName & ".csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
                Promoted = Table.PromoteHeaders(Raw, [PromoteAllScalars=true])
            in
                Promoted
in
    Output

// --- Example Table Queries ---
// dim_city:
let Source = LoadTable("analytics", "dim_city") in Source

// dim_date:
let
    Source = LoadTable("analytics", "dim_date"),
    Typed = Table.TransformColumnTypes(Source, {{"date_key", Int64.Type}, {"date", type date}, {"year", Int64.Type}}, "en-US")
in
    Typed

// fact_weather:
let
    Source = LoadTable("analytics", "fact_weather"),
    Typed = Table.TransformColumnTypes(Source, {{"city_id", Int64.Type}, {"date_key", Int64.Type}, {"observation_time_utc", type datetimezone}, {"temperature_c", type number}, {"rain_mm", type number}}, "en-US")
in
    Typed

// fact_air_quality:
let
    Source = LoadTable("analytics", "fact_air_quality"),
    Typed = Table.TransformColumnTypes(Source, {{"city_id", Int64.Type}, {"date_key", Int64.Type}, {"observation_time_utc", type datetimezone}, {"pm2_5", type number}, {"pm10", type number}, {"us_aqi", type number}, {"european_aqi", type number}}, "en-US")
in
    Typed
