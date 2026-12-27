# Bibliographic source notes

Checked on 2026-12-24 UTC against the proposal at `6ab9f9f`. This revision contains two explicit web citations in §1. The registry and source manifest were absent, so these notes make no claims about registry identifiers, coverage or priority.

## Named web citations

**Filippo Valsorda, [The NIST Elliptic Curves Seeds Bounty Has Been Claimed](https://words.filippo.io/seeds-solved/), October 16, 2026.** The page byline identifies the author. The HTML time element agrees with the publication date in the article metadata. Two requests returned the same 19,290 bytes and SHA-256 digest.

```text
2d85609969f0226fe991f739bd7d2885aa09e47e582c4d05c9c3a225983234e8
```

**Anthropic, [page cited in the proposal](https://www.anthropic.com/research/ecdsa-curve-origins).** The publisher returned HTTP 403. The URL also appears in Valsorda’s article. Page title, byline, publication date and digest remain unverified. No error response was recorded as a publication.

## Federal Register source records

The [timeline](timeline.md) identifies the event and dates for each notice. The issuing agency is the National Institute of Standards and Technology, U.S. Department of Commerce. Each link points to the specific Federal Register text response checked here.

| Notice | Publication date | Bytes | SHA-256 of the fetched response |
| --- | --- | ---: | --- |
| [94-12218](https://www.federalregister.gov/documents/full_text/text/1994/05/19/94-12218.txt) | 1994-05-19 | 14414 | `57d70eb9a76e8937498031e796cc8b93d71f041892b92ea9c8e01205c5c3cfbf` |
| [97-12341](https://www.federalregister.gov/documents/full_text/text/1997/05/13/97-12341.txt) | 1997-05-13 | 5861 | `874ece634b963fdbdc399c287fa980f7a423036dac5cf0a344647908532a8aae` |
| [98-33167](https://www.federalregister.gov/documents/full_text/text/1998/12/15/98-33167.txt) | 1998-12-15 | 15408 | `830287a4c797f37a4ed838c2bf63a872ccf4da5c1663cecc04e4b5c093546635` |
| [00-3450](https://www.federalregister.gov/documents/full_text/text/2000/02/15/00-3450.txt) | 2000-02-15 | 5698 | `3a07889519146024c209cbf41a5f6f6cc9ab9c71bc2ee40e0ed1097cf105745b` |
| [01-17297](https://www.federalregister.gov/documents/full_text/text/2001/07/11/01-17297.txt) | 2001-07-11 | 5439 | `7e9dfb36ce277517ec4f06020e7c22316f06c6362cc7cd8db8dc75371886b166` |
| [02-26132](https://www.federalregister.gov/documents/full_text/text/2002/10/15/02-26132.txt) | 2002-10-15 | 5629 | `8b7e08ff34db700c9faaa691ed76a787fd372a84b73fba161c89eb42fdcd9427` |
| [E9-13513](https://www.federalregister.gov/documents/full_text/text/2009/06/09/E9-13513.txt) | 2009-06-09 | 8196 | `df27982fb22dd2ae522206dd0a67892ff3871ebccdaa67c8d98b334ad00dcc73` |
| [2013-17396](https://www.federalregister.gov/documents/full_text/text/2013/07/19/2013-17396.txt) | 2013-07-19 | 6604 | `f66ba35faf991483a4bdea64c4a624c0ad450a93dc966e6988010a850f4ea285` |
| [2015-26539](https://www.federalregister.gov/documents/full_text/text/2015/10/20/2015-26539.txt) | 2015-10-20 | 9754 | `67989dc59937d29314125fdbc9caeab0504e09433a01c30f2daf88608eb81f16` |
| [2019-23742](https://www.federalregister.gov/documents/full_text/text/2019/10/31/2019-23742.txt) | 2019-10-31 | 12190 | `9fb3b6bdc7bf2db3479d319fc6d7ba8f634f3586c3585d735591ec7c4aa4ef71` |
| [2023-02273](https://www.federalregister.gov/documents/full_text/text/2023/02/03/2023-02273.txt) | 2023-02-03 | 20329 | `4eccaa55165681860df0fa2fb3cfebf7b86b8bf54fa91ada6b7f2a50a15e1bfc` |

Digests cover the complete HTTP response body returned with `Accept-Encoding: identity`, before HTML parsing, character decoding or whitespace normalization. The Federal Register text endpoints include presentation markup. A change to that markup can change a digest. These hashes cannot authenticate separate NIST PDFs or substitute for the project’s parameter-source manifest.
