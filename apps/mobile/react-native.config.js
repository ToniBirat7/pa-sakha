// Optional peers of expo-router that the app does not use: never compile or link them
// (they are the largest native builds in the tree).
const unused = ['react-native-reanimated', 'react-native-worklets', 'react-native-gesture-handler']

module.exports = {
  dependencies: Object.fromEntries(
    unused.map((name) => [name, { platforms: { android: null, ios: null } }]),
  ),
}
