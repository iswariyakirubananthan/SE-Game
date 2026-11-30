"""Generate original equation-grid puzzles and matching SVG artwork."""

import base64
import random


class PuzzleService:
    """Creates puzzles locally; answers stay in the server-side game session."""

    @classmethod
    def generate_puzzle(cls):
        equations = []
        for _ in range(6):
            operation = random.choice(("+", "−", "×", "÷"))
            if operation == "×":
                first, second = random.randint(2, 9), random.randint(2, 9)
                result = first * second
            elif operation == "÷":
                second, result = random.randint(2, 9), random.randint(2, 9)
                first = second * result
            else:
                first, second = random.randint(2, 20), random.randint(2, 20)
                if operation == "−" and second > first:
                    first, second = second, first
                result = first + second if operation == "+" else first - second
            equations.append([first, operation, second, "=", result])

        missing_row = random.randrange(len(equations))
        missing_column = random.randrange(2)
        solution = equations[missing_row][missing_column * 2]
        equations[missing_row][missing_column * 2] = None

        row_height = 58
        top = 96
        height = top + row_height * len(equations) + 10
        grid = []
        for column in range(6):
            x = 20 + column * 144
            grid.append(f'<line x1="{x}" y1="{top}" x2="{x}" y2="{height - 10}"/>')
        for row in range(len(equations) + 1):
            y = top + row * row_height
            grid.append(f'<line x1="20" y1="{y}" x2="740" y2="{y}"/>')

        cell_contents = []
        for row_index, equation in enumerate(equations):
            y = top + row_index * row_height + 39
            for column_index, value in enumerate(equation):
                x = 92 + column_index * 144
                if value is None:
                    cell_contents.append(
                        f'<g transform="translate({x - 15} {y - 19})">'
                        '<path d="M5 22 C9 24 13 19 17 10 C19 6 22 5 25 7 '
                        'C23 13 21 20 15 24 C12 27 8 27 5 24 Z" fill="#ffb31a"/>'
                        '<path d="M20 6 C21 2 24 1 27 3" fill="none" '
                        'stroke="#55a630" stroke-width="3" stroke-linecap="round"/>'
                        '</g>'
                    )
                else:
                    color = "#e5484d" if value in ("+", "−", "×", "÷", "=") else "#5145e5"
                    font_size = 34 if isinstance(value, int) else 32
                    cell_contents.append(
                        f'<text x="{x}" y="{y}" fill="{color}" '
                        f'font-size="{font_size}">{value}</text>'
                    )

        svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="760" height="{height}" viewBox="0 0 760 {height}">
  <rect width="760" height="{height}" rx="16" fill="#ffffff"/>
  <text x="54" y="67" fill="#bd4646" font-family="Georgia,serif" font-size="21">Six Equations</text>
  <g stroke="#d9f3dc" stroke-width="1">{''.join(grid)}</g>
  <g text-anchor="middle" dominant-baseline="middle" font-family="Georgia,serif">{''.join(cell_contents)}</g>
</svg>"""
        image_data = base64.b64encode(svg.encode("utf-8")).decode("ascii")
        return {
            "question": f"data:image/svg+xml;base64,{image_data}",
            "solution": solution,
            "is_fallback": False
        }
