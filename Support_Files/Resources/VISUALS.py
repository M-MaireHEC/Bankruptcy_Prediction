
from IMPORTS import *
from Support_Files.Resources.CONFIG import PNG_DIR, MAX_GAP_MONTHS
from Tools import Lazy_read
from CONFIG import HTML_DIR, SVG_DIR


#All visuals for report

def Bankruptcy_Histogram(show:bool=False):
    df = Lazy_read()
    df = df.select("DATE","EXIT_FLAG").filter(pl.col("EXIT_FLAG").str.to_uppercase() == "BANKRUPTCY").collect()
    fig = px.histogram(df, x="DATE",nbins=56, text_auto = True)
    fig.update_layout(xaxis_title="Exit date", yaxis_title="Number of bankruptcies", title=f"Number of bankruptcies allowing a {MAX_GAP_MONTHS} months max gap")

    fig.show() if show else None
    fig.write_image(SVG_DIR/f"Bankruptcy_Histogram_{MAX_GAP_MONTHS}_max_gap.svg")
    fig.write_image(PNG_DIR/f"Bankruptcy_Histogram_{MAX_GAP_MONTHS}_max_gap.png")
    fig.write_html(HTML_DIR/f"Bankruptcy_Histogram.html_{MAX_GAP_MONTHS}_max_gap.html")

def Liquidation_Histogram(show:bool=False):
    df = Lazy_read()
    df = df.select("DATE","EXIT_FLAG").filter(pl.col("EXIT_FLAG").str.to_uppercase() == "LIQUIDATION").collect()
    fig = px.histogram(df, x="DATE",nbins=56, text_auto = True)
    fig.update_layout(xaxis_title = "Exit date", yaxis_title = "Number of liquidations", title = f"Number of liquidation allowing a {MAX_GAP_MONTHS} months max gap")
    fig.show() if show else None
    fig.write_image(SVG_DIR/f"Liquidation_Histogram_{MAX_GAP_MONTHS}_max_gap.svg")
    fig.write_image(PNG_DIR/f"Liquidation_Histogram_{MAX_GAP_MONTHS}_max_gap.png")
    fig.write_html(HTML_DIR/f"Liquidation_Histogram.html_{MAX_GAP_MONTHS}_max_gap.html")

def Liquidation_Bankruptcy_Histogram(show:bool=False):
    df = Lazy_read()
    df = df.select("DATE","EXIT_FLAG").filter(pl.col("EXIT_FLAG").str.to_uppercase().is_in(["LIQUIDATION","BANKRUPTCY"])).collect()
    fig = px.histogram(df, x="DATE", nbins=56, text_auto = True)
    fig.update_layout(xaxis_title="Exit date", yaxis_title="Number of liquidations or bankruptcies",
                      title=f"Number of liquidation and bankrupcties allowing a {MAX_GAP_MONTHS} months max gap")
    fig.show() if show else None
    fig.write_image(SVG_DIR / f"Liquidation_Bankruptcy_Histogram_{MAX_GAP_MONTHS}_max_gap.svg")
    fig.write_image(PNG_DIR / f"Liquidation_Bankruptcy_Histogram_{MAX_GAP_MONTHS}_max_gap.png")
    fig.write_html(HTML_DIR / f"Liquidation_Bankruptcy_Histogram.html_{MAX_GAP_MONTHS}_max_gap.html")


if __name__ == "__main__":
    Bankruptcy_Histogram(show=True)
    Liquidation_Histogram(show=True)
    Liquidation_Bankruptcy_Histogram(show=True)