# C2PA verification fixtures

`synthetic-signed.jpg` is a locally generated white test image with a C2PA
created-action assertion. It was signed for this test with the public ES256
**test-only** credentials from the c2pa-python repository. `test-anchor.pem`
contains the intermediate test CA certificate from the same fixture chain.
No signing key ships with this project. The test certificate chain expires in
2030 and should then be replaced. The optional tests verify it with the
explicit test anchor and also check the untrusted and altered cases.

The upstream fixture source is
[contentauth/c2pa-python at d74e331](https://github.com/contentauth/c2pa-python/tree/d74e331b845f8c65009984b2c5e58a4700abebec/tests/fixtures).
The upstream project specifies [MIT](https://github.com/contentauth/c2pa-python/blob/d74e331b845f8c65009984b2c5e58a4700abebec/LICENSE-MIT)
and [Apache-2.0](https://github.com/contentauth/c2pa-python/blob/d74e331b845f8c65009984b2c5e58a4700abebec/LICENSE-APACHE)
licenses.
