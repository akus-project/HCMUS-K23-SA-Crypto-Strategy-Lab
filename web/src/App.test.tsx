import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { App } from "./App";

function getSymbolSelect(chartNumber: number) {
  return screen.getByLabelText(`Chart ${chartNumber} symbol`);
}

describe("realtime dashboard", () => {
  it("renders four independent charts with their own context", () => {
    render(<App />);

    expect(screen.getAllByRole("article")).toHaveLength(4);
    expect(getSymbolSelect(1)).toHaveValue("BTCUSDT");
    expect(getSymbolSelect(2)).toHaveValue("BTCUSDT");
    expect(getSymbolSelect(3)).toHaveValue("ETHUSDT");
    expect(getSymbolSelect(4)).toHaveValue("ETHUSDT");
    expect(screen.getByLabelText("Chart 1 timeframe 5m")).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(screen.getByLabelText("Chart 2 timeframe 15m")).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(screen.getByLabelText("Chart 3 timeframe 1h")).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(screen.getByLabelText("Chart 4 timeframe 4h")).toHaveAttribute(
      "aria-pressed",
      "true",
    );
  });

  it("changes the symbol of only the edited chart", () => {
    render(<App />);

    fireEvent.change(getSymbolSelect(1), { target: { value: "ETHUSDT" } });

    expect(getSymbolSelect(1)).toHaveValue("ETHUSDT");
    expect(getSymbolSelect(2)).toHaveValue("BTCUSDT");
    expect(getSymbolSelect(3)).toHaveValue("ETHUSDT");
    expect(getSymbolSelect(4)).toHaveValue("ETHUSDT");
  });

  it("changes the timeframe of only the edited chart", () => {
    render(<App />);

    fireEvent.click(screen.getByLabelText("Chart 1 timeframe 1h"));

    expect(screen.getByLabelText("Chart 1 timeframe 1h")).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(screen.getByLabelText("Chart 1 timeframe 5m")).toHaveAttribute(
      "aria-pressed",
      "false",
    );
    expect(screen.getByLabelText("Chart 2 timeframe 15m")).toHaveAttribute(
      "aria-pressed",
      "true",
    );
  });

  it("shows an empty state instead of presenting data as live", () => {
    render(<App />);

    expect(screen.getAllByText("No market data")).toHaveLength(4);
    expect(screen.getByText("Feed offline")).toBeInTheDocument();
    expect(screen.queryByText("Binance live")).not.toBeInTheDocument();
  });
});
