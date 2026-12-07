/**
 * Rebuild a message's rendered text from its tokens while preserving the exact
 * source separator (space, newline, punctuation adjacency) captured per token.
 *
 * Backend token/span events carry `pre`, the verbatim source text between the
 * previous token and this one. Selecting an alternative candidate only changes
 * that token's `kannada`, so concatenating `pre + kannada` updates one token
 * without rebuilding the whole sentence or inserting spaces before punctuation.
 *
 * Tokens that predate `pre` fall back to a single space between them.
 */
export function joinTokenText(tokens = []) {
  return tokens
    .map((token, index) => {
      const separator =
        token.pre !== undefined && token.pre !== null
          ? token.pre
          : index === 0
          ? ""
          : " ";
      return `${separator}${token.kannada ?? ""}`;
    })
    .join("");
}
