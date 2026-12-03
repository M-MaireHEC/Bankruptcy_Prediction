
from IMPORTS import *
from sklearn.metrics import roc_curve, roc_auc_score, precision_recall_curve, average_precision_score
from Tools import Lazy_read
from CONFIG import HTML_DIR, SVG_DIR, PNG_DIR, MAX_GAP_MONTHS

#Model curve colours: fixed order, one per curve (blue, orange, aqua, yellow); reference lines in grey
CURVE_COLORS:Final = ["#257de0", "#f47230", "#00b894", "#f2a600"]
REFERENCE_GREY:Final = "#8c8c8c"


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

#Shared look of the model curves: white background, light grid, square plot on [0, 1] x [0, 1]
#legend_top: put the legend in the top-right corner (PR curves) instead of bottom-right (ROC curves)
def Curve_Layout(fig, title:str, x_title:str, y_title:str, legend_top:bool=False):
    legend = dict(x=0.98, y=0.98, xanchor="right", yanchor="top") if legend_top else dict(x=0.98, y=0.02, xanchor="right", yanchor="bottom")
    fig.update_layout(title=title, xaxis_title=x_title, yaxis_title=y_title, template="simple_white",
                      width=650, height=600, legend=dict(**legend, bgcolor="rgba(255,255,255,0.8)"),
                      hovermode="closest")
    fig.update_xaxes(range=[0, 1], showgrid=True, gridcolor="#e7e7e7", constrain="domain")
    fig.update_yaxes(range=[0, 1.01], showgrid=True, gridcolor="#e7e7e7", scaleanchor="x", scaleratio=1)

def Save_Figure(fig, file_name:str, show:bool):
    fig.show() if show else None
    fig.write_image(SVG_DIR/f"{file_name}.svg")
    fig.write_image(PNG_DIR/f"{file_name}.png", scale=2)
    fig.write_html(HTML_DIR/f"{file_name}.html")

#ROC curve: true positive rate (bankrupt firms caught) against false positive rate (healthy firms flagged)
#curves = {"label": (y_true, proba)}, one line per model; the diagonal is a random guess (AUC = 0.5)
def ROC_Curve(curves:dict, model:str, horizon:int, split:str="test", show:bool=False):
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=[0, 1], y=[0, 1], mode="lines", name="Random guess (AUC = 0.5)",
                             line=dict(color=REFERENCE_GREY, width=1.5, dash="dash"), hoverinfo="skip"))
    for (label, (y, proba)), color in zip(curves.items(), CURVE_COLORS):
        fpr, tpr, thresholds = roc_curve(y, proba)
        fig.add_trace(go.Scatter(x=fpr, y=tpr, mode="lines", name=f"{label} (AUC = {roc_auc_score(y, proba):.3f})",
                                 line=dict(color=color, width=2), customdata=thresholds,
                                 hovertemplate="FPR %{x:.3f}<br>TPR %{y:.3f}<br>Threshold %{customdata:.3f}<extra>" + label + "</extra>"))
    Curve_Layout(fig, f"{model}: ROC curve, {horizon}-month horizon ({split} set)", "False positive rate", "True positive rate")
    Save_Figure(fig, f"ROC_{model.replace(' ', '_')}_{horizon}M_{split}", show)

#Precision-recall curve: share of flagged firms that really exit (precision) against share of exits caught (recall)
#Better than ROC when positives are rare; the flat line is a random guess (precision = share of positives)
def PR_Curve(curves:dict, model:str, horizon:int, split:str="test", show:bool=False):
    fig = go.Figure()
    for (label, (y, proba)), color in zip(curves.items(), CURVE_COLORS):
        precision, recall, thresholds = precision_recall_curve(y, proba)
        fig.add_trace(go.Scatter(x=recall, y=precision, mode="lines", name=f"{label} (AP = {average_precision_score(y, proba):.3f})",
                                 line=dict(color=color, width=2, shape="hv"), customdata=np.append(thresholds, np.nan),
                                 hovertemplate="Recall %{x:.3f}<br>Precision %{y:.3f}<br>Threshold %{customdata:.3f}<extra>" + label + "</extra>"))
        base = float(np.mean(y))
        fig.add_trace(go.Scatter(x=[0, 1], y=[base, base], mode="lines", name=f"Random guess, {label} ({base:.3f})",
                                 line=dict(color=color, width=1.5, dash="dot"), hoverinfo="skip"))
    Curve_Layout(fig, f"{model}: precision-recall curve, {horizon}-month horizon ({split} set)", "Recall", "Precision", legend_top=True)
    Save_Figure(fig, f"PR_{model.replace(' ', '_')}_{horizon}M_{split}", show)


if __name__ == "__main__":
    Bankruptcy_Histogram(show=True)
    Liquidation_Histogram(show=True)
    Liquidation_Bankruptcy_Histogram(show=True)