// Reject anything a script does not understand: a silently ignored flag looks like success.
export function checkArgs(script, argv, values, flags = []) {
  for (let i = 0; i < argv.length; i++) {
    if (flags.includes(argv[i])) continue;
    if (values.includes(argv[i]) && i + 1 < argv.length) { i++; continue; }
    console.error(`${script}: unknown option or missing value: ${argv[i]} (accepted: ${[...values, ...flags].join(' ')})`);
    process.exit(2);
  }
}
