// =============================================================================
// Fortnox – Hämta verifikationer (Vouchers) med OAuth 2.0
// =============================================================================
// Konfiguration:
//   1. Ersätt CLIENT_ID, CLIENT_SECRET och REFRESH_TOKEN med dina värden.
//   2. FINANCIAL_YEAR_ID – sätt till det räkenskapsår du vill hämta (nummer
//      från /financialyears). Lämna null för att hämta senaste året.
//   3. MAX_PAGES – max antal sidor per paginering (500 poster/sida).
//      Sätt till null för att hämta allt.
// =============================================================================

let
    // -------------------------------------------------------------------------
    // Konfiguration – fyll i dina värden
    // -------------------------------------------------------------------------
    CLIENT_ID     = "DIN_CLIENT_ID",
    CLIENT_SECRET = "DIN_CLIENT_SECRET",
    REFRESH_TOKEN = "DIN_REFRESH_TOKEN",
    FINANCIAL_YEAR_ID = null,   // null = hämta senaste räkenskapsåret automatiskt
    MAX_PAGES     = null,       // null = ingen begränsning

    BASE_URL      = "https://api.fortnox.se/api/3",
    TOKEN_URL     = "https://apps.fortnox.se/oauth-v1/token",

    // -------------------------------------------------------------------------
    // Steg 1 – Hämta access token via refresh token (OAuth 2.0)
    // -------------------------------------------------------------------------
    // OBS: Text.Replace tar bort eventuella radbrytningar som base64-kodningen
    // kan lägga in – Fortnox returnerar annars 400 Bad Request.
    BasicCredentials = Text.Replace(
        Text.Replace(
            Binary.ToText(
                Text.ToBinary(CLIENT_ID & ":" & CLIENT_SECRET, TextEncoding.Ascii),
                BinaryEncoding.Base64
            ),
            "#(lf)", ""
        ),
        "#(cr)", ""
    ),

    TokenBody = Text.ToBinary(
        "grant_type=refresh_token&refresh_token=" & Uri.EscapeDataString(REFRESH_TOKEN),
        TextEncoding.Ascii
    ),

    TokenResponse = Web.Contents(
        TOKEN_URL,
        [
            Headers = [
                #"Authorization" = "Basic " & BasicCredentials,
                #"Content-Type"  = "application/x-www-form-urlencoded"
            ],
            Content = TokenBody
        ]
    ),
    TokenJson    = Json.Document(TokenResponse),
    AccessToken  = TokenJson[access_token],
    AuthHeader   = [ #"Authorization" = "Bearer " & AccessToken ],

    // -------------------------------------------------------------------------
    // Hjälpfunktion – GET mot Fortnox API
    // -------------------------------------------------------------------------
    FortnoxGet = (path as text, optional queryParams as record) as record =>
        let
            Url      = BASE_URL & path,
            Options  = [
                Headers = AuthHeader,
                Query   = if queryParams = null then [] else queryParams
            ],
            Response = Web.Contents(Url, Options),
            Result   = Json.Document(Response)
        in
            Result,

    // -------------------------------------------------------------------------
    // Hjälpfunktion – paginering
    // -------------------------------------------------------------------------
    GetAllPages = (path as text, collectionKey as text, baseParams as record) as list =>
        let
            GetPage = (page as number) as record =>
                FortnoxGet(
                    path,
                    Record.Combine({ baseParams, [ limit = "500", page = Number.ToText(page) ] })
                ),

            FirstPage   = GetPage(1),
            Meta        = if Record.HasFields(FirstPage, "MetaInformation")
                          then FirstPage[MetaInformation]
                          else [],
            TotalPages  = if Record.HasFields(Meta, "@TotalPages")
                          then Number.From(Meta[#"@TotalPages"])
                          else 1,
            PageLimit   = if MAX_PAGES = null then TotalPages
                          else Number.Min(TotalPages, MAX_PAGES),
            PageNumbers = List.Numbers(1, PageLimit),
            AllPages    = List.Transform(PageNumbers, each GetPage(_)),
            AllItems    = List.Combine(
                List.Transform(AllPages, each
                    if Record.HasFields(_, collectionKey) then Record.Field(_, collectionKey)
                    else {}
                )
            )
        in
            AllItems,

    // -------------------------------------------------------------------------
    // Steg 2 – Hämta räkenskapsår
    // -------------------------------------------------------------------------
    FinancialYearsData = FortnoxGet("/financialyears"),
    FinancialYears     = FinancialYearsData[FinancialYears],

    // Välj räkenskapsår
    SelectedYearId =
        if FINANCIAL_YEAR_ID <> null then FINANCIAL_YEAR_ID
        else
            let
                Sorted = List.Sort(FinancialYears, each -Number.From(_[Id]))
            in
                List.First(Sorted)[Id],

    // -------------------------------------------------------------------------
    // Steg 3 – Hämta alla verifikationshuvuden (paginerat)
    // -------------------------------------------------------------------------
    VoucherSummaries = GetAllPages(
        "/vouchers",
        "Vouchers",
        [ financialyear = Number.ToText(SelectedYearId) ]
    ),

    // -------------------------------------------------------------------------
    // Steg 4 – Hämta detaljer + rader per verifikation
    // -------------------------------------------------------------------------
    GetVoucherDetail = (series as text, number as number) as record =>
        let
            Path   = "/vouchers/" & Uri.EscapeDataString(series) & "/" & Number.ToText(number),
            Params = [ financialyear = Number.ToText(SelectedYearId) ],
            Data   = FortnoxGet(Path, Params)
        in
            if Record.HasFields(Data, "Voucher") then Data[Voucher] else [],

    ExpandRows = (summary as record) as list =>
        let
            Series  = summary[VoucherSeries],
            Number_ = Number.From(summary[VoucherNumber]),
            Detail  = GetVoucherDetail(Series, Number_),
            TxDate  = if Record.HasFields(Detail, "TransactionDate") then Detail[TransactionDate] else null,
            Desc    = if Record.HasFields(Detail, "Description")     then Detail[Description]     else "",
            Rows    = if Record.HasFields(Detail, "VoucherRows")     then Detail[VoucherRows]     else {},
            Expanded = List.Transform(
                Rows,
                each [
                    financial_year_id      = SelectedYearId,
                    voucher_series         = Series,
                    voucher_number         = Number_,
                    transaction_date       = TxDate,
                    description            = Desc,
                    account                = if Record.HasFields(_, "Account")                then _[Account]                else null,
                    cost_center            = if Record.HasFields(_, "CostCenter")             then _[CostCenter]             else null,
                    project                = if Record.HasFields(_, "Project")                then _[Project]                else null,
                    debit                  = if Record.HasFields(_, "Debit")                  then Number.From(_[Debit])     else 0,
                    credit                 = if Record.HasFields(_, "Credit")                 then Number.From(_[Credit])    else 0,
                    transaction_information = if Record.HasFields(_, "TransactionInformation") then _[TransactionInformation] else ""
                ]
            )
        in
            Expanded,

    // -------------------------------------------------------------------------
    // Steg 5 – Kombinera alla rader till en platt lista
    // -------------------------------------------------------------------------
    AllRows = List.Combine(List.Transform(VoucherSummaries, each ExpandRows(_))),

    // -------------------------------------------------------------------------
    // Steg 6 – Konvertera till tabell och sätt datatyper
    // -------------------------------------------------------------------------
    AsTable = Table.FromList(AllRows, Splitter.SplitByNothing(), null, null, ExtraValues.Error),
    Expanded = Table.ExpandRecordColumn(
        AsTable,
        "Column1",
        {
            "financial_year_id", "voucher_series", "voucher_number",
            "transaction_date",  "description",    "account",
            "cost_center",       "project",        "debit",
            "credit",            "transaction_information"
        }
    ),

    WithTypes = Table.TransformColumnTypes(
        Expanded,
        {
            { "financial_year_id",       Int64.Type   },
            { "voucher_series",          type text    },
            { "voucher_number",          Int64.Type   },
            { "transaction_date",        type date    },
            { "description",             type text    },
            { "account",                 Int64.Type   },
            { "cost_center",             type text    },
            { "project",                 type text    },
            { "debit",                   type number  },
            { "credit",                  type number  },
            { "transaction_information", type text    }
        }
    )

in
    WithTypes
